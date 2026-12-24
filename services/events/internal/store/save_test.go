package store_test

import (
	"slices"
	"sync"
	"testing"
	"time"

	"github.com/simonlartey/instead-ai/services/events/contract"
	"github.com/simonlartey/instead-ai/services/events/internal/store"
	"github.com/simonlartey/instead-ai/services/events/internal/testkit"
)

func save(t *testing.T, s *store.Store, events ...contract.Event) []store.Result {
	t.Helper()

	results, err := s.SaveEvents(t.Context(), events)
	if err != nil {
		t.Fatal(err)
	}

	return results
}

func TestEachEventGetsItsOwnResult(t *testing.T) {
	owner, s := testkit.Database(t), testkit.Store(t)
	code := testkit.PersonCode(t, owner, 1)

	unknownArea := testkit.Search(3, code)
	unknownArea.CommunityID = 99
	simulatedInRealArea := testkit.Search(4, code)
	simulatedInRealArea.Source = contract.SourceSimulator
	simulatedInRealArea.CommunityID = testkit.RealArea

	results := save(t, s,
		testkit.Search(1, code),
		testkit.Search(1, code),
		testkit.Search(2, "someone who stopped sharing"),
		unknownArea,
		simulatedInRealArea,
	)
	expected := []store.Result{store.Saved, store.Duplicate, store.Ignored, store.Refused, store.Refused}

	if !slices.Equal(results, expected) {
		t.Fatalf("results are %v, not %v", results, expected)
	}

	if again := save(t, s, testkit.Search(1, code)); again[0] != store.Duplicate {
		t.Fatalf("a repeated event is %v", again[0])
	}

	if count := testkit.Count(t, owner, "SELECT count(*) FROM demand_events e JOIN event_outbox o ON o.event_id = e.id"); count != 1 {
		t.Fatalf("%d events are saved with an outbox entry", count)
	}
}

func TestValuesAreSavedAsSent(t *testing.T) {
	owner, s := testkit.Database(t), testkit.Store(t)
	event := testkit.Search(1, testkit.PersonCode(t, owner, 1))
	budget, window := int32(2000), "evening"
	event.BudgetCents, event.TimeWindow = &budget, &window
	event.CommunityID = testkit.RealArea

	save(t, s, event)

	if testkit.Count(t, owner, `
SELECT count(*) FROM demand_events
WHERE id = $1 AND schema_version = 1 AND event_type = 'search_completed' AND source = 'app'
    AND community_id = 2 AND NOT is_synthetic AND person_code = $2 AND category = 'meals'
    AND budget_cents = 2000 AND currency = 'USD' AND time_window = 'evening'
    AND needs = '{quiet,wifi}' AND outcome IS NULL AND occurred_at = $3`,
		event.ID, event.PersonCode, event.OccurredAt) != 1 {
		t.Fatal("the saved event differs from the one that was sent")
	}
}

func TestOneBadEventDoesNotStopTheOthers(t *testing.T) {
	owner, s := testkit.Database(t), testkit.Store(t)
	code := testkit.PersonCode(t, owner, 1)

	// The contract refuses this earlier. The database is the last guard.
	bad := testkit.Search(2, code)
	bad.Category = "my own words"

	results, err := s.SaveEvents(t.Context(), []contract.Event{testkit.Search(1, code), bad, testkit.Search(3, code)})

	if err == nil || err.Error() != "database error 23514" {
		t.Fatalf("the error should name only its code: %v", err)
	}

	if !slices.Equal(results, []store.Result{store.Saved, store.Failed, store.Saved}) {
		t.Fatalf("results are %v", results)
	}
}

func TestStoppingWhileAnEventIsSaved(t *testing.T) {
	owner, s := testkit.Database(t), testkit.Store(t)
	code := testkit.PersonCode(t, owner, 1)

	// Flask has deleted the code, but not yet committed.
	stopping, err := owner.Begin(t.Context())
	if err != nil {
		t.Fatal(err)
	}
	if _, err := stopping.Exec(t.Context(), "DELETE FROM demand_person_codes WHERE code = $1", code); err != nil {
		t.Fatal(err)
	}

	saved := make(chan store.Result, 1)

	go func() {
		results, _ := s.SaveEvents(t.Context(), []contract.Event{testkit.Search(1, code)})
		saved <- results[0]
	}()

	testkit.Eventually(t, "the insert waits for the person", func() bool {
		return testkit.Count(t, owner, "SELECT count(*) FROM pg_stat_activity WHERE usename = 'instead_events' AND wait_event_type = 'Lock'") == 1
	})

	if err := stopping.Commit(t.Context()); err != nil {
		t.Fatal(err)
	}

	if result := <-saved; result != store.Ignored {
		t.Fatalf("the result is %v, not ignored", result)
	}

	if testkit.Count(t, owner, "SELECT count(*) FROM demand_events") != 0 {
		t.Fatal("an event was saved after the person stopped sharing")
	}
}

func TestStoppingAtAnyMomentLeavesNothing(t *testing.T) {
	owner, s := testkit.Database(t), testkit.Store(t)

	for round := range 100 {
		code := testkit.PersonCode(t, owner, round+1)

		var both sync.WaitGroup

		both.Go(func() {
			for number := range 5 {
				if _, err := s.SaveEvents(t.Context(), []contract.Event{testkit.Search(round*10+number, code)}); err != nil {
					t.Error(err)
				}
			}
		})
		both.Go(func() {
			time.Sleep(time.Duration(round%20) * 500 * time.Microsecond)
			if _, err := owner.Exec(t.Context(), "DELETE FROM demand_person_codes WHERE code = $1", code); err != nil {
				t.Error(err)
			}
		})
		both.Wait()
	}

	if left := testkit.Count(t, owner, "SELECT count(*) FROM demand_events") +
		testkit.Count(t, owner, "SELECT count(*) FROM event_outbox"); left != 0 {
		t.Fatalf("%d rows are left", left)
	}
}
