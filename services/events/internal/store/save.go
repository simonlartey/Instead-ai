package store

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strings"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"

	"github.com/simonlartey/instead-ai/services/events/contract"
)

const (
	foreignKeyViolation = "23503"
	saveAttempts        = 3
)

// Result says what happened to one event.
type Result int

const (
	// Failed means that nothing is known to be saved. Sending again is safe.
	Failed Result = iota
	Saved
	Duplicate
	// Ignored means that the person no longer shares.
	Ignored
	// Refused means that the area does not exist or does not allow the source.
	Refused
)

const saveEvents = `
WITH incoming AS (
    SELECT * FROM jsonb_to_recordset($1::jsonb) AS e(
        id uuid, schema_version smallint, event_type varchar, source varchar,
        community_id integer, person_code varchar, category varchar,
        budget_cents integer, currency varchar, time_window varchar,
        needs varchar[], outcome varchar, occurred_at timestamptz
    )
), placed AS (
    SELECT i.*, c.is_synthetic
    FROM incoming i JOIN communities c ON c.id = i.community_id
    WHERE i.source <> 'simulator' OR c.is_synthetic
), allowed AS (
    SELECT p.* FROM placed p
    JOIN demand_person_codes d ON d.code = p.person_code
), saved AS (
    INSERT INTO demand_events (
        id, schema_version, event_type, source, community_id, is_synthetic,
        person_code, category, budget_cents, currency, time_window, needs,
        outcome, occurred_at
    )
    SELECT id, schema_version, event_type, source, community_id, is_synthetic,
        person_code, category, budget_cents, currency, time_window, needs,
        outcome, occurred_at
    FROM allowed ORDER BY id
    ON CONFLICT (id) DO NOTHING
    RETURNING id
), queued AS (
    INSERT INTO event_outbox (event_id) SELECT id FROM saved
)
SELECT i.id::text,
    EXISTS (SELECT 1 FROM placed p WHERE p.id = i.id),
    EXISTS (SELECT 1 FROM allowed a WHERE a.id = i.id),
    EXISTS (SELECT 1 FROM saved s WHERE s.id = i.id)
FROM incoming i`

// SaveEvents saves the events and their outbox entries in one transaction.
// The results are in the order of the events.
func (s *Store) SaveEvents(ctx context.Context, events []contract.Event) ([]Result, error) {
	results, err := s.saveTogether(ctx, events)

	if err != nil && len(events) > 1 && isAboutTheData(err) {
		// One event must not stop the others.
		results = make([]Result, len(events))
		err = nil

		for i, event := range events {
			single, singleErr := s.saveTogether(ctx, []contract.Event{event})
			if singleErr != nil {
				err = errors.Join(err, singleErr)
				continue
			}
			results[i] = single[0]
		}
	}

	if results == nil {
		results = make([]Result, len(events))
	}

	return results, err
}

func (s *Store) saveTogether(ctx context.Context, events []contract.Event) ([]Result, error) {
	var err error

	// A person can stop sharing between the lookup of the code and the
	// insert. The database then refuses the event, and a second look no
	// longer finds the code.
	for range saveAttempts {
		var results []Result

		results, err = s.trySave(ctx, events)
		if err == nil {
			return results, nil
		}

		var problem *pgconn.PgError
		if !errors.As(err, &problem) || problem.Code != foreignKeyViolation {
			break
		}
	}

	return nil, err
}

func (s *Store) trySave(ctx context.Context, events []contract.Event) ([]Result, error) {
	// PostgreSQL would insert the same ID twice in one statement only once,
	// but both would look new.
	first := make(map[string]int, len(events))
	unique := make([]contract.Event, 0, len(events))

	for i, event := range events {
		if _, found := first[event.ID]; !found {
			first[event.ID] = i
			unique = append(unique, event)
		}
	}

	body, err := json.Marshal(unique)
	if err != nil {
		return nil, fmt.Errorf("encode the events: %w", err)
	}

	rows, err := s.pool.Query(ctx, saveEvents, string(body))
	if err != nil {
		return nil, describe(err)
	}

	found := make(map[string]Result, len(unique))

	var (
		id                         string
		isPlaced, isAllowed, isNew bool
	)

	_, err = pgx.ForEachRow(rows, []any{&id, &isPlaced, &isAllowed, &isNew}, func() error {
		switch {
		case isNew:
			found[id] = Saved
		case isAllowed:
			found[id] = Duplicate
		case isPlaced:
			found[id] = Ignored
		default:
			found[id] = Refused
		}

		return nil
	})
	if err != nil {
		return nil, describe(err)
	}

	results := make([]Result, len(events))
	for i, event := range events {
		results[i] = found[event.ID]

		if results[i] == Saved && first[event.ID] != i {
			results[i] = Duplicate
		}
	}

	return results, nil
}

func isAboutTheData(err error) bool {
	var answer *pgconn.PgError

	return errors.As(err, &answer) &&
		(strings.HasPrefix(answer.Code, "22") || strings.HasPrefix(answer.Code, "23"))
}
