package receive

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/simonlartey/instead-ai/services/events/contract"
	"github.com/simonlartey/instead-ai/services/events/internal/ops"
	"github.com/simonlartey/instead-ai/services/events/internal/store"
	"github.com/simonlartey/instead-ai/services/events/internal/testkit"
)

const secret = "a-secret-for-tests-only-0123456789"

type fakeSaver struct {
	mutex   sync.Mutex
	result  store.Result
	err     error
	batches []int
	// If set, saving waits until it is closed.
	gate chan struct{}
}

func (f *fakeSaver) SaveEvents(_ context.Context, events []contract.Event) ([]store.Result, error) {
	if f.gate != nil {
		<-f.gate
	}

	f.mutex.Lock()
	defer f.mutex.Unlock()
	f.batches = append(f.batches, len(events))

	results := make([]store.Result, len(events))
	for i := range results {
		results[i] = f.result
	}

	return results, f.err
}

func (f *fakeSaver) saved() int {
	f.mutex.Lock()
	defer f.mutex.Unlock()

	total := 0
	for _, size := range f.batches {
		total += size
	}

	return total
}

func newReceiver(t *testing.T, saver Saver, change func(*Options)) (*Receiver, *bytes.Buffer) {
	t.Helper()

	rules, err := contract.Load()
	if err != nil {
		t.Fatal(err)
	}

	options := Options{Secret: secret, QueueSize: 100, BatchSize: 10, Linger: time.Millisecond, Writers: 1}
	if change != nil {
		change(&options)
	}

	log := &bytes.Buffer{}
	receiver := New(options, rules, saver, ops.NewLogger(log, "test"), &ops.Metrics{})

	return receiver, log
}

func newRequest(t *testing.T, event any) *http.Request {
	t.Helper()

	body, err := json.Marshal(event)
	if err != nil {
		t.Fatal(err)
	}

	request := httptest.NewRequestWithContext(t.Context(), http.MethodPost, "/internal/events", bytes.NewReader(body))
	request.Header.Set("Authorization", "Bearer "+secret)
	request.Header.Set("Content-Type", "application/json")

	return request
}

func send(receiver *Receiver, request *http.Request) *httptest.ResponseRecorder {
	response := httptest.NewRecorder()
	receiver.ServeHTTP(response, request)

	return response
}

func search(number int) contract.Event {
	return testkit.Search(number, strings.Repeat("ab", 32))
}

func TestOnlyCompleteRequestsReachTheDatabase(t *testing.T) {
	for name, test := range map[string]struct {
		change func(*http.Request)
		code   int
	}{
		"no secret":            {func(r *http.Request) { r.Header.Del("Authorization") }, 401},
		"a wrong secret":       {func(r *http.Request) { r.Header.Set("Authorization", "Bearer wrong") }, 401},
		"the secret alone":     {func(r *http.Request) { r.Header.Set("Authorization", secret) }, 401},
		"another content type": {func(r *http.Request) { r.Header.Set("Content-Type", "text/plain") }, 415},
		"a body that is too large": {func(r *http.Request) {
			r.Body = http.NoBody
			*r = *r.Clone(r.Context())
			r.Body = readCloser{strings.NewReader(strings.Repeat(" ", maxBodyBytes+1))}
		}, 413},
		"no body": {func(r *http.Request) { r.Body = http.NoBody }, 422},
	} {
		t.Run(name, func(t *testing.T) {
			saver := &fakeSaver{result: store.Saved}
			receiver, _ := newReceiver(t, saver, nil)
			receiver.Start()

			request := newRequest(t, search(1))
			test.change(request)

			if response := send(receiver, request); response.Code != test.code {
				t.Fatalf("the status is %d, not %d", response.Code, test.code)
			}

			receiver.Finish()

			if saver.saved() != 0 {
				t.Fatal("the event reached the database")
			}
		})
	}
}

type readCloser struct{ *strings.Reader }

func (readCloser) Close() error { return nil }

func TestARequestFromTheAppIsRefused(t *testing.T) {
	receiver, _ := newReceiver(t, &fakeSaver{result: store.Saved}, nil)
	event := search(1)
	event.EventType = "need_requested"

	if response := send(receiver, newRequest(t, event)); response.Code != http.StatusUnprocessableEntity {
		t.Fatalf("the status is %d", response.Code)
	}
}

func TestEachResultHasItsAnswer(t *testing.T) {
	for name, test := range map[string]struct {
		result store.Result
		err    error
		code   int
		status string
	}{
		"saved":     {store.Saved, nil, 201, "accepted"},
		"duplicate": {store.Duplicate, nil, 200, "duplicate"},
		"ignored":   {store.Ignored, nil, 200, "ignored"},
		"refused":   {store.Refused, nil, 422, "refused"},
		"failed":    {store.Failed, errors.New("the database can't be reached"), 503, "not saved"},
	} {
		t.Run(name, func(t *testing.T) {
			receiver, _ := newReceiver(t, &fakeSaver{result: test.result, err: test.err}, nil)
			receiver.Start()
			defer receiver.Finish()

			response := send(receiver, newRequest(t, search(1)))

			if response.Code != test.code || !strings.Contains(response.Body.String(), `"`+test.status+`"`) {
				t.Fatalf("the answer is %d %s", response.Code, response.Body)
			}

			if (response.Header().Get("Retry-After") != "") != (test.code == 503) {
				t.Fatal("only a 503 asks to try again")
			}
		})
	}
}

func TestAcceptedIsSaidOnlyAfterSaving(t *testing.T) {
	saver := &fakeSaver{result: store.Saved, gate: make(chan struct{})}
	receiver, _ := newReceiver(t, saver, nil)
	receiver.Start()

	answered := make(chan int, 1)
	request := newRequest(t, search(1))

	go func() { answered <- send(receiver, request).Code }()

	select {
	case code := <-answered:
		t.Fatalf("answered %d before the event was saved", code)
	case <-time.After(100 * time.Millisecond):
	}

	close(saver.gate)

	if code := <-answered; code != http.StatusCreated {
		t.Fatalf("the status is %d", code)
	}

	receiver.Finish()
}

func TestAFullQueueTurnsEventsAway(t *testing.T) {
	saver := &fakeSaver{result: store.Saved, gate: make(chan struct{})}
	receiver, _ := newReceiver(t, saver, func(options *Options) {
		options.QueueSize = 3
		options.BatchSize = 1
	})
	receiver.Start()

	// One is being saved and three wait.
	codes := make(chan int, 4)

	for number := range 4 {
		request := newRequest(t, search(number))
		go func() { codes <- send(receiver, request).Code }()

		expected := max(number, 0)
		testkit.Eventually(t, "the event waits", func() bool {
			return len(receiver.queue) == expected
		})
	}

	response := send(receiver, newRequest(t, search(9)))
	if response.Code != http.StatusServiceUnavailable || receiver.queueFull.Value() != 1 {
		t.Fatalf("the status is %d", response.Code)
	}

	close(saver.gate)

	for range 4 {
		if code := <-codes; code != http.StatusCreated {
			t.Fatalf("a waiting event got %d", code)
		}
	}

	receiver.Finish()
}

func TestEventsAreSavedTogether(t *testing.T) {
	saver := &fakeSaver{result: store.Saved}
	receiver, _ := newReceiver(t, saver, func(options *Options) { options.Linger = 100 * time.Millisecond })

	var clients sync.WaitGroup

	for number := range 30 {
		request := newRequest(t, search(number))
		clients.Go(func() { send(receiver, request) })
	}

	testkit.Eventually(t, "every event waits", func() bool { return len(receiver.queue) == 30 })
	receiver.Start()
	clients.Wait()
	receiver.Finish()

	if saver.saved() != 30 || len(saver.batches) != 3 {
		t.Fatalf("the batches are %v", saver.batches)
	}
}

func TestStoppingSavesWhatWasTaken(t *testing.T) {
	saver := &fakeSaver{result: store.Saved, gate: make(chan struct{})}
	receiver, _ := newReceiver(t, saver, nil)
	receiver.Start()

	mux := http.NewServeMux()
	mux.Handle("POST /internal/events", receiver)
	server := httptest.NewServer(mux)

	codes := make(chan int, 20)

	for number := range 20 {
		request := newRequest(t, search(number))
		request.RequestURI = ""
		request.URL.Scheme, request.URL.Host = "http", strings.TrimPrefix(server.URL, "http://")

		go func() {
			response, err := http.DefaultClient.Do(request)
			if err != nil {
				codes <- 0
				return
			}
			_ = response.Body.Close()
			codes <- response.StatusCode
		}()
	}

	testkit.Eventually(t, "the events wait", func() bool { return len(receiver.queue) >= 10 })
	time.Sleep(50 * time.Millisecond)

	stopped := make(chan error, 1)

	go func() { stopped <- server.Config.Shutdown(context.Background()) }()

	time.Sleep(50 * time.Millisecond)
	close(saver.gate)

	if err := <-stopped; err != nil {
		t.Fatal(err)
	}

	receiver.Finish()

	accepted := 0
	for range 20 {
		if <-codes == http.StatusCreated {
			accepted++
		}
	}

	if accepted != 20 || saver.saved() != 20 {
		t.Fatalf("%d were accepted and %d saved", accepted, saver.saved())
	}
}

func TestLogsHoldTheRequestIDAndNothingFromTheEvent(t *testing.T) {
	receiver, log := newReceiver(t, &fakeSaver{result: store.Saved}, nil)
	receiver.Start()

	event := search(1)
	request := newRequest(t, event)
	request.Header.Set("X-Request-ID", "request-12345")
	send(receiver, request)

	unsafe := newRequest(t, map[string]string{"query": "private words"})
	unsafe.Header.Set("X-Request-ID", "not an id\n")
	response := send(receiver, unsafe)
	receiver.Finish()

	if id := response.Header().Get("X-Request-ID"); len(id) != 32 {
		t.Fatalf("the request ID is %q", id)
	}

	if !strings.Contains(log.String(), `"request_id":"request-12345"`) {
		t.Fatalf("the request ID is missing: %s", log)
	}

	for _, value := range []string{event.ID, event.PersonCode, event.Category, "private words", "not an id", secret} {
		if strings.Contains(log.String(), value) {
			t.Errorf("the log has %q", value)
		}
	}
}

func TestSomeoneWhoStopsWhileTheirEventWaits(t *testing.T) {
	owner, events := testkit.Database(t), testkit.Store(t)
	receiver, _ := newReceiver(t, events, nil)
	code := testkit.PersonCode(t, owner, 7)
	answered := make(chan *httptest.ResponseRecorder, 1)
	request := newRequest(t, testkit.Search(1, code))

	go func() { answered <- send(receiver, request) }()

	testkit.Eventually(t, "the event waits", func() bool { return len(receiver.queue) == 1 })
	testkit.Run(t, owner, "DELETE FROM demand_person_codes WHERE code = $1", code)
	receiver.Start()

	if response := <-answered; !strings.Contains(response.Body.String(), "ignored") {
		t.Fatalf("the answer is %s", response.Body)
	}

	receiver.Finish()

	if testkit.Count(t, owner, "SELECT count(*) FROM demand_events") != 0 {
		t.Fatal("the event was saved after the person stopped sharing")
	}
}
