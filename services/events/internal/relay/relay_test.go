package relay

import (
	"bytes"
	"context"
	"errors"
	"io"
	"net/url"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/redis/go-redis/v9"

	"github.com/simonlartey/instead-ai/services/events/internal/ops"
	"github.com/simonlartey/instead-ai/services/events/internal/store"
	"github.com/simonlartey/instead-ai/services/events/internal/testkit"
)

var quick = Options{
	BatchSize:    50,
	Lease:        time.Second,
	Idle:         5 * time.Millisecond,
	FirstDelay:   10 * time.Millisecond,
	LongestDelay: 50 * time.Millisecond,
}

func openStream(t *testing.T, address string, limit int64) *RedisStream {
	t.Helper()

	stream, err := OpenStream(address, testkit.Stream, limit)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = stream.Close() })

	return stream
}

func newRelay(options Options, outbox Outbox, stream Stream) *Relay {
	return New(options, outbox, stream, ops.NewLogger(io.Discard, "test"), &ops.Metrics{})
}

// start runs a relay and returns a function that stops it and waits.
func start(t *testing.T, relay *Relay) func() {
	t.Helper()

	ctx, cancel := context.WithCancel(t.Context())
	done := make(chan struct{})

	go func() {
		defer close(done)
		relay.Run(ctx)
	}()

	stop := func() {
		cancel()
		<-done
	}
	t.Cleanup(stop)

	return stop
}

const waitingQuery = "SELECT count(*) FROM event_outbox WHERE sent_at IS NULL"

func expectSent(t *testing.T, client *redis.Client, count, times int) {
	t.Helper()

	sent := testkit.Sent(t, client)
	for number := 1; number <= count; number++ {
		if found := sent[testkit.EventID(number)]; found != times {
			t.Fatalf("event %d is %d times in the stream, not %d", number, found, times)
		}
	}
}

func TestTwoRelaysNeverClaimTheSameEventAtOnce(t *testing.T) {
	owner, client := testkit.Database(t), testkit.Redis(t)
	testkit.AddWaiting(t, owner, 2000)

	options := quick
	options.Lease = time.Minute

	for range 2 {
		start(t, newRelay(options, testkit.Store(t), openStream(t, testkit.RedisURL(t), 100_000)))
	}

	testkit.Eventually(t, "every event is sent", func() bool {
		return testkit.Count(t, owner, waitingQuery) == 0
	})
	expectSent(t, client, 2000, 1)
}

// stopsBeforeMarking is a relay's view of the database when the process ends
// right after Redis has the events.
type stopsBeforeMarking struct {
	*store.Store
	stop context.CancelFunc
}

func (s stopsBeforeMarking) MarkSent(context.Context, []string) error {
	s.stop()

	return errors.New("the process is gone")
}

func TestARelayThatStopsAfterSendingLosesNothing(t *testing.T) {
	owner, client := testkit.Database(t), testkit.Redis(t)
	testkit.AddWaiting(t, owner, 20)
	stream := openStream(t, testkit.RedisURL(t), 1000)

	ctx, cancel := context.WithCancel(t.Context())
	newRelay(quick, stopsBeforeMarking{testkit.Store(t), cancel}, stream).Run(ctx)

	expectSent(t, client, 20, 1)

	if waiting := testkit.Count(t, owner, waitingQuery); waiting != 20 {
		t.Fatalf("%d events still wait, not 20", waiting)
	}

	start(t, newRelay(quick, testkit.Store(t), stream))
	testkit.Eventually(t, "another relay takes over", func() bool {
		return testkit.Count(t, owner, waitingQuery) == 0
	})
	expectSent(t, client, 20, 2)
}

func TestRedisStopsAndStartsAgain(t *testing.T) {
	owner, client := testkit.Database(t), testkit.Redis(t)
	address, err := url.Parse(testkit.RedisURL(t))
	if err != nil {
		t.Fatal(err)
	}

	// Only the host changes, so that both use the same database.
	proxy := testkit.NewProxy(t, address.Host)
	address.Host = proxy.Address
	stream := openStream(t, address.String(), 1000)
	relay := newRelay(quick, testkit.Store(t), stream)

	testkit.AddWaiting(t, owner, 1)
	start(t, relay)
	testkit.Eventually(t, "the first event is sent", func() bool {
		return testkit.Count(t, owner, waitingQuery) == 0
	})

	proxy.SetDown(true)
	testkit.Run(t, owner, "DELETE FROM demand_events")
	testkit.AddWaiting(t, owner, 30)
	time.Sleep(300 * time.Millisecond)

	if waiting := testkit.Count(t, owner, waitingQuery); waiting != 30 {
		t.Fatalf("%d events wait during the outage, not 30", waiting)
	}

	proxy.SetDown(false)
	testkit.Eventually(t, "the events are sent after the outage", func() bool {
		return testkit.Count(t, owner, waitingQuery) == 0
	})

	if sent := testkit.Sent(t, client); len(sent) != 30 {
		t.Fatalf("%d events are in the stream, not 30", len(sent))
	}
}

func TestAWipedRedisIsFilledAgain(t *testing.T) {
	owner, client := testkit.Database(t), testkit.Redis(t)
	events := testkit.Store(t)
	started := time.Now().Add(-time.Second)

	testkit.AddWaiting(t, owner, 40)
	start(t, newRelay(quick, events, openStream(t, testkit.RedisURL(t), 1000)))
	testkit.Eventually(t, "the events are sent", func() bool {
		return testkit.Count(t, owner, waitingQuery) == 0
	})

	if err := client.Del(t.Context(), testkit.Stream).Err(); err != nil {
		t.Fatal(err)
	}

	if count, err := events.Resend(t.Context(), started, time.Now().Add(time.Second)); err != nil || count != 40 {
		t.Fatalf("%d events wait again (%v)", count, err)
	}

	testkit.Eventually(t, "the events are sent again", func() bool {
		return testkit.Count(t, owner, waitingQuery) == 0
	})
	expectSent(t, client, 40, 1)
}

func TestAFullStreamDropsNothing(t *testing.T) {
	owner, client := testkit.Database(t), testkit.Redis(t)
	ctx := t.Context()
	testkit.AddWaiting(t, owner, 25)

	if err := client.XGroupCreateMkStream(ctx, testkit.Stream, "readers", "0").Err(); err != nil {
		t.Fatal(err)
	}

	options := quick
	options.BatchSize = 5
	start(t, newRelay(options, testkit.Store(t), openStream(t, testkit.RedisURL(t), 10)))

	testkit.Eventually(t, "the stream is full", func() bool {
		return testkit.Count(t, owner, waitingQuery) == 15
	})
	time.Sleep(200 * time.Millisecond)

	if length := client.XLen(ctx, testkit.Stream).Val(); length != 10 {
		t.Fatalf("the stream has %d entries, not 10", length)
	}

	// A reader confirms what it gets. Only that makes room.
	read := map[string]bool{}

	testkit.Eventually(t, "the reader gets every event", func() bool {
		streams, err := client.XReadGroup(ctx, &redis.XReadGroupArgs{
			Group: "readers", Consumer: "one", Streams: []string{testkit.Stream, ">"}, Count: 4, Block: 10 * time.Millisecond,
		}).Result()
		if err != nil {
			return len(read) == 25
		}

		for _, message := range streams[0].Messages {
			read[message.Values["event_id"].(string)] = true
			client.XAck(ctx, testkit.Stream, "readers", message.ID)
		}

		return len(read) == 25
	})
}

func TestTidyKeepsWhatAnyGroupStillNeeds(t *testing.T) {
	client := testkit.Redis(t)
	stream := openStream(t, testkit.RedisURL(t), 1000)
	ctx := t.Context()

	tidy := func() int64 {
		t.Helper()

		if err := stream.Tidy(ctx); err != nil {
			t.Fatal(err)
		}

		return client.XLen(ctx, testkit.Stream).Val()
	}
	read := func(group string, count int64) []redis.XMessage {
		t.Helper()

		streams, err := client.XReadGroup(ctx, &redis.XReadGroupArgs{
			Group: group, Consumer: "one", Streams: []string{testkit.Stream, ">"}, Count: count,
		}).Result()
		if err != nil {
			t.Fatal(err)
		}

		return streams[0].Messages
	}

	if length := tidy(); length != 0 {
		t.Fatalf("a missing stream has %d entries", length)
	}

	entries := make([]store.Entry, 10)
	for i := range entries {
		entries[i] = store.Entry{EventID: testkit.EventID(i), SchemaVersion: 1}
	}
	stream.Send(ctx, entries)

	if length := tidy(); length != 10 {
		t.Fatalf("without readers, %d of 10 entries are left", length)
	}

	client.XGroupCreate(ctx, testkit.Stream, "fast", "0")
	client.XGroupCreate(ctx, testkit.Stream, "slow", "0")

	for _, message := range read("fast", 10) {
		client.XAck(ctx, testkit.Stream, "fast", message.ID)
	}

	if length := tidy(); length != 10 {
		t.Fatalf("the slow group has read nothing, but %d of 10 entries are left", length)
	}

	messages := read("slow", 6)
	for _, message := range messages[3:] {
		client.XAck(ctx, testkit.Stream, "slow", message.ID)
	}

	// The slow group has not confirmed the first three.
	if length := tidy(); length != 10 {
		t.Fatalf("%d of 10 entries are left", length)
	}

	for _, message := range messages[:3] {
		client.XAck(ctx, testkit.Stream, "slow", message.ID)
	}

	// The last confirmed entry stays, and the four that nobody has read.
	if length := tidy(); length != 5 {
		t.Fatalf("%d entries are left, not 5", length)
	}

	// Older than its event can be, so no reader can use it.
	client.Del(ctx, testkit.Stream)
	client.XAdd(ctx, &redis.XAddArgs{Stream: testkit.Stream, ID: "1000-1", Values: []any{"event_id", "old"}})

	if length := tidy(); length != 0 {
		t.Fatal("an entry without an event stays")
	}
}

func TestRedisWithoutMemoryLosesNothing(t *testing.T) {
	owner, client := testkit.Database(t), testkit.Redis(t)
	ctx := t.Context()

	limits, err := client.ConfigGet(ctx, "maxmemory").Result()
	if err != nil {
		t.Fatal(err)
	}

	restore := func() { client.ConfigSet(context.Background(), "maxmemory", limits["maxmemory"]) }
	defer restore()

	client.ConfigSet(ctx, "maxmemory", "1")
	testkit.AddWaiting(t, owner, 10)
	relay := newRelay(quick, testkit.Store(t), openStream(t, testkit.RedisURL(t), 1000))
	start(t, relay)

	testkit.Eventually(t, "the relay tries more than once", func() bool {
		return testkit.Count(t, owner, "SELECT min(attempts) FROM event_outbox") > 2
	})

	if testkit.Count(t, owner, waitingQuery) != 10 || relay.retried.Value() < 20 {
		t.Fatal("an event was marked as sent, or a failure was not counted")
	}

	restore()
	testkit.Eventually(t, "the events are sent when there is memory", func() bool {
		return testkit.Count(t, owner, waitingQuery) == 0
	})
	expectSent(t, client, 10, 1)
}

func TestNothingIsSentAboutSomeoneWhoStopped(t *testing.T) {
	owner, client := testkit.Database(t), testkit.Redis(t)
	testkit.AddWaiting(t, owner, 5)
	testkit.Run(t, owner, "DELETE FROM demand_person_codes")

	stop := start(t, newRelay(quick, testkit.Store(t), openStream(t, testkit.RedisURL(t), 1000)))
	time.Sleep(100 * time.Millisecond)
	stop()

	if sent := testkit.Sent(t, client); len(sent) != 0 {
		t.Fatalf("%d deleted events were sent", len(sent))
	}
}

type fakeOutbox struct {
	mutex    sync.Mutex
	failures int
	entries  []store.Entry
	delays   []time.Duration
	marked   []string
}

func (f *fakeOutbox) Claim(context.Context, int, time.Duration) ([]store.Entry, error) {
	f.mutex.Lock()
	defer f.mutex.Unlock()

	if f.failures > 0 {
		f.failures--

		return nil, errors.New("the database is gone")
	}

	entries := f.entries
	f.entries = nil

	return entries, nil
}

func (f *fakeOutbox) MarkSent(_ context.Context, ids []string) error {
	f.mutex.Lock()
	defer f.mutex.Unlock()
	f.marked = append(f.marked, ids...)

	return nil
}

func (f *fakeOutbox) Release(_ context.Context, _ store.Entry, delay time.Duration) error {
	f.mutex.Lock()
	defer f.mutex.Unlock()
	f.delays = append(f.delays, delay)

	return nil
}

type fakeStream struct{ refuses string }

func (fakeStream) HasRoom(context.Context) (bool, error) { return true, nil }
func (fakeStream) Tidy(context.Context) error            { return nil }
func (f fakeStream) Send(_ context.Context, entries []store.Entry) []error {
	failures := make([]error, len(entries))
	for i, entry := range entries {
		if entry.EventID == f.refuses {
			failures[i] = errors.New("refused")
		}
	}

	return failures
}

func TestOnlyTheEventThatFailedIsTriedAgain(t *testing.T) {
	outbox := &fakeOutbox{entries: []store.Entry{{EventID: "a", Attempts: 1}, {EventID: "b", Attempts: 1}, {EventID: "c", Attempts: 1}}}
	relay := newRelay(quick, outbox, fakeStream{refuses: "b"})

	if result := relay.round(t.Context()); result != failed {
		t.Fatalf("the round ended with %v", result)
	}

	if strings.Join(outbox.marked, "") != "ac" || len(outbox.delays) != 1 {
		t.Fatalf("marked %v, released %d", outbox.marked, len(outbox.delays))
	}
}

func TestADatabaseOutageDoesNotEndTheRelay(t *testing.T) {
	outbox := &fakeOutbox{failures: 3, entries: []store.Entry{{EventID: "a", Attempts: 1}}}

	var log bytes.Buffer

	relay := New(quick, outbox, fakeStream{}, ops.NewLogger(&log, "test"), &ops.Metrics{})
	stop := start(t, relay)
	testkit.Eventually(t, "the event is sent after the outage", func() bool { return relay.sent.Value() == 1 })
	stop()

	if strings.Count(log.String(), "could not be claimed") != 3 {
		t.Fatalf("the outage was not logged: %s", log.String())
	}
}

func TestDelaysGrowUpToALimit(t *testing.T) {
	relay := newRelay(Options{FirstDelay: time.Second, LongestDelay: 30 * time.Second}, nil, nil)

	for _, test := range []struct {
		failures int
		longest  time.Duration
	}{{1, time.Second}, {2, 2 * time.Second}, {5, 16 * time.Second}, {6, 30 * time.Second}, {32000, 30 * time.Second}} {
		different := map[time.Duration]bool{}

		for range 200 {
			delay := relay.delay(test.failures)
			different[delay] = true

			if delay < test.longest/2 || delay > test.longest {
				t.Fatalf("after %d failures the delay is %v", test.failures, delay)
			}
		}

		if len(different) < 100 {
			t.Fatal("the delays are not spread")
		}
	}
}
