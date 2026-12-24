// Package testkit connects tests to a throwaway PostgreSQL and Redis. The
// tests empty both. See services/events/README.md.
package testkit

import (
	"context"
	"fmt"
	"io"
	"net"
	"os"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/redis/go-redis/v9"

	"github.com/simonlartey/instead-ai/services/events/contract"
	"github.com/simonlartey/instead-ai/services/events/internal/store"
)

const (
	InventedArea = 1
	RealArea     = 2
	Stream       = "events-test"
)

func setting(t testing.TB, name string) string {
	t.Helper()

	value := os.Getenv(name)
	if value == "" {
		if os.Getenv("CI") != "" {
			t.Fatalf("%s is not set", name)
		}
		t.Skipf("%s is not set", name)
	}

	return value
}

// ServiceURL is the address with the restricted role of the service.
func ServiceURL(t testing.TB) string { return setting(t, "EVENTS_TEST_DATABASE_URL") }

func RedisURL(t testing.TB) string { return setting(t, "EVENTS_TEST_REDIS_URL") }

// Database empties the tables, adds two areas and returns an owner's pool.
func Database(t testing.TB) *pgxpool.Pool {
	t.Helper()

	url := setting(t, "EVENTS_TEST_OWNER_URL")
	if config, err := pgx.ParseConfig(url); err != nil || !strings.Contains(config.Database, "test") {
		t.Fatal(`the name of the test database must contain "test"`)
	}

	owner, err := pgxpool.New(t.Context(), url)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(owner.Close)

	Run(t, owner, "TRUNCATE communities, demand_person_codes, demand_events, event_outbox, consumer_requests RESTART IDENTITY CASCADE")
	Run(t, owner, `
INSERT INTO communities (name, latitude, longitude, radius_km, time_zone, minimum_group_size, is_synthetic)
VALUES ('Invented', 1, 1, 5, 'UTC', 5, true), ('Real', 2, 2, 5, 'UTC', 11, false)`)

	return owner
}

func Store(t testing.TB) *store.Store {
	t.Helper()

	opened, err := store.Open(ServiceURL(t), 4)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(opened.Close)

	return opened
}

// Redis returns a client for a stream that is empty.
func Redis(t testing.TB) *redis.Client {
	t.Helper()

	options, err := redis.ParseURL(RedisURL(t))
	if err != nil {
		t.Fatal(err)
	}

	client := redis.NewClient(options)
	t.Cleanup(func() { _ = client.Close() })

	if err := client.Del(t.Context(), Stream).Err(); err != nil {
		t.Fatal(err)
	}

	return client
}

func Run(t testing.TB, owner *pgxpool.Pool, statement string, values ...any) {
	t.Helper()

	if _, err := owner.Exec(t.Context(), statement, values...); err != nil {
		t.Fatal(err)
	}
}

func Count(t testing.TB, owner *pgxpool.Pool, query string, values ...any) int {
	t.Helper()

	var count int
	if err := owner.QueryRow(t.Context(), query, values...).Scan(&count); err != nil {
		t.Fatal(err)
	}

	return count
}

// PersonCode adds the code of a person who shares.
func PersonCode(t testing.TB, owner *pgxpool.Pool, number int) string {
	t.Helper()

	code := fmt.Sprintf("%064x", number)
	Run(t, owner, "INSERT INTO demand_person_codes VALUES ($1) ON CONFLICT DO NOTHING", code)

	return code
}

func EventID(number int) string {
	return fmt.Sprintf("00000000-0000-4000-8000-%012x", number)
}

func Search(number int, code string) contract.Event {
	return contract.Event{
		ID:            EventID(number),
		SchemaVersion: 1,
		EventType:     contract.TypeSearch,
		Source:        contract.SourceApp,
		CommunityID:   InventedArea,
		PersonCode:    code,
		Category:      "meals",
		Currency:      "USD",
		Needs:         []string{"quiet", "wifi"},
		OccurredAt:    time.Now().UTC().Truncate(time.Microsecond),
	}
}

// AddWaiting saves events the way Flask does, with their outbox entries.
func AddWaiting(t testing.TB, owner *pgxpool.Pool, count int) {
	t.Helper()

	code := PersonCode(t, owner, 1)
	Run(t, owner, `
WITH added AS (
    INSERT INTO demand_events (id, schema_version, event_type, source, community_id, is_synthetic,
        person_code, category, currency, needs, occurred_at)
    SELECT ('00000000-0000-4000-8000-' || lpad(to_hex(n), 12, '0'))::uuid, 1, 'need_requested', 'app',
        1, true, $1, 'meals', 'USD', '{}', now()
    FROM generate_series(1, $2::int) n RETURNING id
)
INSERT INTO event_outbox (event_id, next_attempt_at) SELECT id, now() - interval '1 minute' FROM added`, code, count)
}

// Sent returns how often each event is in the stream.
func Sent(t testing.TB, client *redis.Client) map[string]int {
	t.Helper()

	entries, err := client.XRange(t.Context(), Stream, "-", "+").Result()
	if err != nil {
		t.Fatal(err)
	}

	sent := map[string]int{}
	for _, entry := range entries {
		id, _ := entry.Values["event_id"].(string)
		sent[id]++

		// Nothing about a person or a wish may be in Redis.
		if len(entry.Values) != 2 || entry.Values["schema_version"] != "1" {
			t.Fatalf("unexpected fields in the stream: %v", entry.Values)
		}
	}

	return sent
}

func Eventually(t testing.TB, what string, isTrue func() bool) {
	t.Helper()

	for deadline := time.Now().Add(20 * time.Second); time.Now().Before(deadline); time.Sleep(20 * time.Millisecond) {
		if isTrue() {
			return
		}
	}

	t.Fatalf("this did not happen in time: %s", what)
}

// Proxy stands between the relay and Redis, so that a test can cut the line.
type Proxy struct {
	Address string

	target string
	mutex  sync.Mutex
	isDown bool
	open   map[net.Conn]struct{}
}

func NewProxy(t testing.TB, target string) *Proxy {
	t.Helper()

	listener, err := (&net.ListenConfig{}).Listen(context.Background(), "tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = listener.Close() })

	proxy := &Proxy{Address: listener.Addr().String(), target: target, open: map[net.Conn]struct{}{}}

	go func() {
		for {
			client, err := listener.Accept()
			if err != nil {
				return
			}
			go proxy.join(client)
		}
	}()

	return proxy
}

func (p *Proxy) join(client net.Conn) {
	defer func() { _ = client.Close() }()

	server, err := (&net.Dialer{}).DialContext(context.Background(), "tcp", p.target)
	if err != nil {
		return
	}
	defer func() { _ = server.Close() }()

	p.mutex.Lock()
	if p.isDown {
		p.mutex.Unlock()
		return
	}
	p.open[client] = struct{}{}
	p.mutex.Unlock()

	go func() {
		_, _ = io.Copy(server, client)
		_ = server.Close()
	}()

	_, _ = io.Copy(client, server)

	p.mutex.Lock()
	delete(p.open, client)
	p.mutex.Unlock()
}

func (p *Proxy) SetDown(isDown bool) {
	p.mutex.Lock()
	defer p.mutex.Unlock()

	p.isDown = isDown
	if isDown {
		for client := range p.open {
			_ = client.Close()
		}
	}
}
