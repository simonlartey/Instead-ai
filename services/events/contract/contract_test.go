package contract

import (
	_ "embed"
	"encoding/json"
	"maps"
	"strings"
	"testing"
	"time"
)

//go:embed examples.json
var examplesFile []byte

type examples struct {
	ValidEvent map[string]any            `json:"valid_event"`
	Valid      map[string]map[string]any `json:"valid"`
	Invalid    map[string]map[string]any `json:"invalid"`
}

func load(t *testing.T) (*Contract, examples) {
	t.Helper()

	contract, err := Load()
	if err != nil {
		t.Fatal(err)
	}

	var cases examples
	if err := json.Unmarshal(examplesFile, &cases); err != nil {
		t.Fatal(err)
	}

	return contract, cases
}

func change(t *testing.T, event, changes map[string]any) []byte {
	t.Helper()

	event = maps.Clone(event)
	for name, value := range changes {
		if value == "(missing)" {
			delete(event, name)
		} else {
			event[name] = value
		}
	}

	body, err := json.Marshal(event)
	if err != nil {
		t.Fatal(err)
	}

	return body
}

func TestSharedExamples(t *testing.T) {
	contract, cases := load(t)

	if len(cases.Valid) == 0 || len(cases.Invalid) == 0 {
		t.Fatal("there are no examples")
	}

	cases.Valid["the valid event"] = nil
	for name, changes := range cases.Valid {
		if _, err := contract.Parse(change(t, cases.ValidEvent, changes)); err != nil {
			t.Errorf("%s: refused", name)
		}
	}

	for name, changes := range cases.Invalid {
		if _, err := contract.Parse(change(t, cases.ValidEvent, changes)); err == nil {
			t.Errorf("%s: accepted", name)
		}
	}
}

func TestEveryFieldIsRead(t *testing.T) {
	contract, cases := load(t)

	event, err := contract.Parse(change(t, cases.ValidEvent, map[string]any{
		"budget_cents": 2000,
		"event_type":   "result_feedback",
		"outcome":      "found",
	}))
	if err != nil {
		t.Fatal(err)
	}

	body, err := json.Marshal(event)
	if err != nil {
		t.Fatal(err)
	}

	var read map[string]any
	if err := json.Unmarshal(body, &read); err != nil {
		t.Fatal(err)
	}

	for name := range cases.ValidEvent {
		if value, found := read[name]; !found || value == nil {
			t.Errorf("%s was not read", name)
		}
	}
}

func TestOtherJSONIsRefused(t *testing.T) {
	contract, cases := load(t)
	valid := string(change(t, cases.ValidEvent, nil))

	for _, body := range []string{
		"", "null", "[]", "{", valid + valid, "[" + valid + "]",
		strings.Replace(valid, `"source"`, `"Source"`, 1),
	} {
		_, err := contract.Parse([]byte(body))
		if err == nil {
			t.Errorf("accepted: %.40q", body)
		} else if err != ErrInvalid {
			t.Errorf("the error may repeat the input: %v", err)
		}
	}
}

func TestWhatThisRouteAccepts(t *testing.T) {
	now := time.Now()

	for name, test := range map[string]struct {
		event    Event
		accepted bool
	}{
		"a search from the app":     {Event{Source: SourceApp, EventType: TypeSearch, OccurredAt: now}, true},
		"a request from the app":    {Event{Source: SourceApp, EventType: "need_requested", OccurredAt: now}, false},
		"feedback from the app":     {Event{Source: SourceApp, EventType: "result_feedback", OccurredAt: now}, false},
		"a simulated request":       {Event{Source: SourceSimulator, EventType: "need_requested", OccurredAt: now}, true},
		"an event past its limit":   {Event{Source: SourceApp, EventType: TypeSearch, OccurredAt: now.Add(-31 * 24 * time.Hour)}, false},
		"an event from the future":  {Event{Source: SourceApp, EventType: TypeSearch, OccurredAt: now.Add(time.Hour)}, false},
		"a clock that is a bit off": {Event{Source: SourceApp, EventType: TypeSearch, OccurredAt: now.Add(time.Minute)}, true},
	} {
		if test.event.IsAcceptedHere(now) != test.accepted {
			t.Errorf("%s: accepted should be %v", name, test.accepted)
		}
	}
}
