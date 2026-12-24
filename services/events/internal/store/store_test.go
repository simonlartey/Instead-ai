package store_test

import (
	"testing"
	"time"

	"github.com/jackc/pgx/v5"

	"github.com/simonlartey/instead-ai/services/events/internal/testkit"
)

func TestAClaimBelongsToOneRelayUntilItEnds(t *testing.T) {
	owner, s := testkit.Database(t), testkit.Store(t)
	testkit.AddWaiting(t, owner, 3)

	first, err := s.Claim(t.Context(), 2, time.Minute)
	if err != nil {
		t.Fatal(err)
	}

	second, err := s.Claim(t.Context(), 10, time.Minute)
	if err != nil {
		t.Fatal(err)
	}

	if len(first) != 2 || len(second) != 1 {
		t.Fatalf("the relays claimed %d and %d events", len(first), len(second))
	}

	// Not a short wait, because the clock of a virtual machine can jump.
	for _, entry := range first {
		testkit.Run(t, owner, "UPDATE event_outbox SET leased_until = now() - interval '1 minute' WHERE event_id = $1", entry.EventID)
	}

	third, err := s.Claim(t.Context(), 10, time.Minute)
	if err != nil {
		t.Fatal(err)
	}

	if len(third) != 2 || third[0].Attempts != 2 {
		t.Fatalf("ended claims were not taken over: %+v", third)
	}

	// The first relay wakes up. It must not free what is no longer its own.
	for _, entry := range first {
		if err := s.Release(t.Context(), entry, 0); err != nil {
			t.Fatal(err)
		}
	}

	if fourth, err := s.Claim(t.Context(), 10, time.Minute); err != nil || len(fourth) != 0 {
		t.Fatalf("%d events were claimed twice at the same time (%v)", len(fourth), err)
	}
}

func TestResendUsesTheTimeRange(t *testing.T) {
	owner, s := testkit.Database(t), testkit.Store(t)
	testkit.AddWaiting(t, owner, 3)
	testkit.Run(t, owner, "UPDATE event_outbox SET sent_at = now() - interval '2 hours' WHERE event_id = $1", testkit.EventID(1))
	testkit.Run(t, owner, "UPDATE event_outbox SET sent_at = now() - interval '5 minutes' WHERE event_id = $1", testkit.EventID(2))

	count, err := s.Resend(t.Context(), time.Now().Add(-time.Hour), time.Now())
	if err != nil || count != 1 {
		t.Fatalf("%d events wait again (%v)", count, err)
	}

	waiting, _, err := s.Backlog(t.Context())
	if err != nil || waiting != 2 {
		t.Fatalf("%d events wait (%v)", waiting, err)
	}
}

func TestTheRoleHasNoOtherRights(t *testing.T) {
	testkit.Database(t)

	service, err := pgx.Connect(t.Context(), testkit.ServiceURL(t))
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = service.Close(t.Context()) }()

	for _, statement := range []string{
		"SELECT * FROM users",
		"SELECT * FROM consent_records",
		"SELECT * FROM consumer_requests",
		"SELECT person_code FROM demand_events",
		"SELECT category FROM demand_events",
		"SELECT name FROM communities",
		"UPDATE demand_events SET category = 'other'",
		"DELETE FROM demand_events",
		"DELETE FROM event_outbox",
		"INSERT INTO demand_person_codes VALUES ('x')",
		"DELETE FROM demand_person_codes",
		"CREATE TABLE extra (id integer)",
		"DROP TABLE event_outbox",
	} {
		if _, err := service.Exec(t.Context(), statement); err == nil {
			t.Errorf("the service may run: %s", statement)
		}
	}
}
