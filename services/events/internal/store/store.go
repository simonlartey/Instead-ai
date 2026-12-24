// Package store holds every SQL statement of this service. Alembic owns the
// tables, so nothing here changes them.
package store

import (
	"context"
	"errors"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/jackc/pgx/v5/pgxpool"
)

type Store struct {
	pool *pgxpool.Pool
}

// Open does not connect yet, so the service can start before its database.
func Open(url string, connections int32) (*Store, error) {
	config, err := pgxpool.ParseConfig(url)
	if err != nil {
		// The cause can repeat the password.
		return nil, errors.New("the database address is not valid")
	}

	config.MaxConns = connections
	config.ConnConfig.ConnectTimeout = 3 * time.Second

	pool, err := pgxpool.NewWithConfig(context.Background(), config)
	if err != nil {
		return nil, errors.New("the database pool could not be created")
	}

	return &Store{pool: pool}, nil
}

func (s *Store) Close() { s.pool.Close() }

func (s *Store) Ping(ctx context.Context) error { return s.pool.Ping(ctx) }

// Entry is one waiting event that this relay has claimed.
type Entry struct {
	EventID       string
	SchemaVersion int
	Attempts      int
	LeasedUntil   time.Time
}

const claim = `
WITH next AS (
    SELECT event_id FROM event_outbox
    WHERE sent_at IS NULL
        AND next_attempt_at <= now()
        AND (leased_until IS NULL OR leased_until <= now())
    ORDER BY next_attempt_at
    LIMIT $1
    FOR UPDATE SKIP LOCKED
), claimed AS (
    UPDATE event_outbox o
    SET leased_until = now() + $2::interval, attempts = LEAST(attempts + 1, 32000)
    FROM next WHERE o.event_id = next.event_id
    RETURNING o.event_id, o.attempts, o.leased_until
)
SELECT c.event_id::text, e.schema_version, c.attempts, c.leased_until
FROM claimed c JOIN demand_events e ON e.id = c.event_id`

// Claim reserves waiting events. Another relay skips them until the lease
// ends, so a relay that stops halfway holds nothing back for long.
func (s *Store) Claim(ctx context.Context, limit int, lease time.Duration) ([]Entry, error) {
	rows, err := s.pool.Query(ctx, claim, limit, lease)
	if err != nil {
		return nil, describe(err)
	}

	entries, err := pgx.CollectRows(rows, pgx.RowToStructByPos[Entry])

	return entries, describe(err)
}

// MarkSent is right for any relay that sent the event, even if its lease
// has ended.
func (s *Store) MarkSent(ctx context.Context, eventIDs []string) error {
	_, err := s.pool.Exec(ctx, `
UPDATE event_outbox SET sent_at = now(), leased_until = NULL
WHERE event_id = ANY($1::uuid[]) AND sent_at IS NULL`, eventIDs)

	return describe(err)
}

// Release gives up a claim and sets the next attempt. It changes nothing if
// another relay has claimed the event since.
func (s *Store) Release(ctx context.Context, entry Entry, delay time.Duration) error {
	_, err := s.pool.Exec(ctx, `
UPDATE event_outbox SET leased_until = NULL, next_attempt_at = now() + $3::interval
WHERE event_id = $1 AND leased_until = $2 AND sent_at IS NULL`,
		entry.EventID, entry.LeasedUntil, delay)

	return describe(err)
}

// Resend makes events that were sent in a time range wait again. Part 5 adds
// receipts, and can then choose the sent events without one instead.
func (s *Store) Resend(ctx context.Context, from, to time.Time) (int64, error) {
	tag, err := s.pool.Exec(ctx, `
UPDATE event_outbox
SET sent_at = NULL, leased_until = NULL, attempts = 0, next_attempt_at = now()
WHERE sent_at >= $1 AND sent_at < $2`, from, to)

	return tag.RowsAffected(), describe(err)
}

// Backlog returns how many events wait, and how long the oldest has waited.
func (s *Store) Backlog(ctx context.Context) (int64, time.Duration, error) {
	var (
		waiting int64
		seconds float64
	)

	err := s.pool.QueryRow(ctx, `
SELECT count(*), COALESCE(EXTRACT(EPOCH FROM now() - min(e.received_at)), 0)::float8
FROM event_outbox o JOIN demand_events e ON e.id = o.event_id
WHERE o.sent_at IS NULL`).Scan(&waiting, &seconds)

	return waiting, time.Duration(seconds * float64(time.Second)), describe(err)
}

// problem leaves out the details of a database error, which can repeat the
// values of a row.
type problem struct {
	summary string
	cause   error
}

func (p problem) Error() string { return p.summary }
func (p problem) Unwrap() error { return p.cause }

func describe(err error) error {
	if err == nil {
		return nil
	}

	var answer *pgconn.PgError
	if errors.As(err, &answer) {
		return problem{"database error " + answer.Code, err}
	}

	if errors.Is(err, context.DeadlineExceeded) {
		return problem{"the database took too long", err}
	}

	return problem{"the database can't be reached", err}
}
