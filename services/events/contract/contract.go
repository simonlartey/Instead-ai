// Package contract checks events against the one JSON Schema that Python
// and Go share.
package contract

import (
	"bytes"
	_ "embed"
	"encoding/json"
	"errors"
	"fmt"
	"slices"
	"time"

	"github.com/santhosh-tekuri/jsonschema/v6"
)

//go:embed demand-event.schema.json
var schemaFile []byte

const (
	SourceApp          = "app"
	SourceSimulator    = "simulator"
	TypeSearch         = "search_completed"
	schemaName         = "demand-event.schema.json"
	maxAge             = 30 * 24 * time.Hour
	maxClockDifference = 5 * time.Minute
)

// ErrInvalid never repeats what was sent.
var ErrInvalid = errors.New("the event does not match the contract")

// Event holds only fixed values and codes.
type Event struct {
	ID            string    `json:"id"`
	SchemaVersion int       `json:"schema_version"`
	EventType     string    `json:"event_type"`
	Source        string    `json:"source"`
	CommunityID   int32     `json:"community_id"`
	PersonCode    string    `json:"person_code"`
	Category      string    `json:"category"`
	BudgetCents   *int32    `json:"budget_cents"`
	Currency      string    `json:"currency"`
	TimeWindow    *string   `json:"time_window"`
	Needs         []string  `json:"needs"`
	Outcome       *string   `json:"outcome"`
	OccurredAt    time.Time `json:"occurred_at"`
}

// Contract is safe for use by many requests at once.
type Contract struct {
	schema *jsonschema.Schema
}

func Load() (*Contract, error) {
	document, err := jsonschema.UnmarshalJSON(bytes.NewReader(schemaFile))
	if err != nil {
		return nil, fmt.Errorf("read the contract: %w", err)
	}

	compiler := jsonschema.NewCompiler()
	compiler.AssertFormat()

	if err := compiler.AddResource(schemaName, document); err != nil {
		return nil, fmt.Errorf("add the contract: %w", err)
	}

	schema, err := compiler.Compile(schemaName)
	if err != nil {
		return nil, fmt.Errorf("compile the contract: %w", err)
	}

	return &Contract{schema: schema}, nil
}

// Parse returns the event only if every field fits the contract.
func (c *Contract) Parse(body []byte) (Event, error) {
	document, err := jsonschema.UnmarshalJSON(bytes.NewReader(body))
	if err != nil {
		return Event{}, ErrInvalid
	}

	if err := c.schema.Validate(document); err != nil {
		return Event{}, ErrInvalid
	}

	var event Event
	if err := json.Unmarshal(body, &event); err != nil {
		return Event{}, ErrInvalid
	}

	slices.Sort(event.Needs)

	return event, nil
}

// IsAcceptedHere reports whether this event may use the internal route.
// Flask saves what a person does together with its event, so the app
// sends only finished searches.
func (e Event) IsAcceptedHere(now time.Time) bool {
	if e.Source == SourceApp && e.EventType != TypeSearch {
		return false
	}

	// An older event would already have been deleted.
	return e.OccurredAt.After(now.Add(-maxAge)) &&
		e.OccurredAt.Before(now.Add(maxClockDifference))
}
