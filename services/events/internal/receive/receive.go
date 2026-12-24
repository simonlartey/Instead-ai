// Package receive saves measurements that Flask and the simulator send, many
// at a time.
package receive

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"errors"
	"io"
	"log/slog"
	"mime"
	"net/http"
	"regexp"
	"strings"
	"sync"
	"time"

	"github.com/simonlartey/instead-ai/services/events/contract"
	"github.com/simonlartey/instead-ai/services/events/internal/ops"
	"github.com/simonlartey/instead-ai/services/events/internal/store"
)

const (
	maxBodyBytes = 4 << 10
	saveTimeout  = 5 * time.Second
)

var requestID = regexp.MustCompile(`^[A-Za-z0-9_-]{8,64}$`)

// Saver is the part of the store that this package needs.
type Saver interface {
	SaveEvents(context.Context, []contract.Event) ([]store.Result, error)
}

type Options struct {
	Secret string
	// QueueSize is how many events may wait for the database.
	QueueSize int
	// BatchSize is how many events are saved in one transaction.
	BatchSize int
	// Linger is how long a batch waits for more events.
	Linger time.Duration
	// Writers is how many batches are saved at the same time.
	Writers int
}

type waiting struct {
	event contract.Event
	// Has room for one result, so a writer never waits for a client.
	result chan store.Result
}

type Receiver struct {
	options  Options
	contract *contract.Contract
	saver    Saver
	log      *slog.Logger
	secret   [sha256.Size]byte
	queue    chan waiting
	writers  sync.WaitGroup

	accepted, duplicate, ignored, refused *ops.Counter
	unauthorized, queueFull, failed       *ops.Counter
}

func New(options Options, rules *contract.Contract, saver Saver, log *slog.Logger, metrics *ops.Metrics) *Receiver {
	r := &Receiver{
		options:      options,
		contract:     rules,
		saver:        saver,
		log:          log,
		secret:       sha256.Sum256([]byte(options.Secret)),
		queue:        make(chan waiting, options.QueueSize),
		accepted:     metrics.Counter("instead_events_accepted_total", "Events saved."),
		duplicate:    metrics.Counter("instead_events_duplicate_total", "Events that were already saved."),
		ignored:      metrics.Counter("instead_events_ignored_total", "Events of people who no longer share."),
		refused:      metrics.Counter("instead_events_refused_total", "Events that do not fit the contract or their area."),
		unauthorized: metrics.Counter("instead_events_unauthorized_total", "Requests without the right secret."),
		queueFull:    metrics.Counter("instead_events_queue_full_total", "Events turned away because too many waited."),
		failed:       metrics.Counter("instead_events_failed_total", "Events that the database did not save."),
	}

	metrics.Gauge(ops.Gauge{
		Name: "instead_events_queue_waiting",
		Help: "Events that wait for the database.",
		Read: func(context.Context) (float64, error) { return float64(len(r.queue)), nil },
	})

	return r
}

// Start runs the writers until Finish.
func (r *Receiver) Start() {
	for range r.options.Writers {
		r.writers.Go(r.write)
	}
}

// Finish saves what still waits. Call it after the server has stopped, when
// no request can add an event.
func (r *Receiver) Finish() {
	close(r.queue)
	r.writers.Wait()
}

func (r *Receiver) write() {
	for first := range r.queue {
		r.save(r.fillBatch(first))
	}
}

func (r *Receiver) fillBatch(first waiting) []waiting {
	batch := append(make([]waiting, 0, r.options.BatchSize), first)
	timer := time.NewTimer(r.options.Linger)

	defer timer.Stop()

	for len(batch) < r.options.BatchSize {
		select {
		case next, isOpen := <-r.queue:
			if !isOpen {
				return batch
			}
			batch = append(batch, next)
		case <-timer.C:
			return batch
		}
	}

	return batch
}

func (r *Receiver) save(batch []waiting) {
	// Not tied to a request, because one client must not stop the others.
	ctx, cancel := context.WithTimeout(context.Background(), saveTimeout)
	defer cancel()

	events := make([]contract.Event, len(batch))
	for i, item := range batch {
		events[i] = item.event
	}

	results, err := r.saver.SaveEvents(ctx, events)
	if err != nil {
		r.log.Error("Events were not saved.", "error", err.Error(), "batch", len(batch))
	}

	for i, item := range batch {
		item.result <- results[i]
	}
}

// ServeHTTP answers "accepted" only after the event is committed.
func (r *Receiver) ServeHTTP(w http.ResponseWriter, request *http.Request) {
	started := time.Now()
	id := request.Header.Get("X-Request-ID")

	if !requestID.MatchString(id) {
		id = newRequestID()
	}

	code, status := r.handle(w, request)

	if code == http.StatusServiceUnavailable {
		w.Header().Set("Retry-After", "1")
	}

	w.Header().Set("X-Request-ID", id)
	ops.Answer(w, code, status)
	r.log.Info("request",
		"request_id", id,
		"method", request.Method,
		"route", "/internal/events",
		"status", code,
		"result", status,
		"duration_ms", float64(time.Since(started).Microseconds())/1000,
	)
}

func (r *Receiver) handle(w http.ResponseWriter, request *http.Request) (int, string) {
	if !r.isAuthorized(request) {
		r.unauthorized.Add(1)

		return http.StatusUnauthorized, "unauthorized"
	}

	mediaType, _, err := mime.ParseMediaType(request.Header.Get("Content-Type"))
	if err != nil || mediaType != "application/json" {
		r.refused.Add(1)

		return http.StatusUnsupportedMediaType, "refused"
	}

	body, err := io.ReadAll(http.MaxBytesReader(w, request.Body, maxBodyBytes))
	if err != nil {
		r.refused.Add(1)

		if tooLarge := (*http.MaxBytesError)(nil); errors.As(err, &tooLarge) {
			return http.StatusRequestEntityTooLarge, "refused"
		}

		return http.StatusBadRequest, "refused"
	}

	event, err := r.contract.Parse(body)
	if err != nil || !event.IsAcceptedHere(time.Now()) {
		r.refused.Add(1)

		return http.StatusUnprocessableEntity, "refused"
	}

	item := waiting{event: event, result: make(chan store.Result, 1)}

	select {
	case r.queue <- item:
	default:
		r.queueFull.Add(1)

		return http.StatusServiceUnavailable, "busy"
	}

	return r.answer(<-item.result)
}

func (r *Receiver) answer(result store.Result) (int, string) {
	switch result {
	case store.Saved:
		r.accepted.Add(1)

		return http.StatusCreated, "accepted"
	case store.Duplicate:
		r.duplicate.Add(1)

		return http.StatusOK, "duplicate"
	case store.Ignored:
		r.ignored.Add(1)

		return http.StatusOK, "ignored"
	case store.Refused:
		r.refused.Add(1)

		return http.StatusUnprocessableEntity, "refused"
	default:
		r.failed.Add(1)

		return http.StatusServiceUnavailable, "not saved"
	}
}

func (r *Receiver) isAuthorized(request *http.Request) bool {
	given, hasScheme := strings.CutPrefix(request.Header.Get("Authorization"), "Bearer ")
	// Hashes have the same length, so the time says nothing about the secret.
	sum := sha256.Sum256([]byte(given))

	return subtle.ConstantTimeCompare(sum[:], r.secret[:]) == 1 && hasScheme
}

func newRequestID() string {
	var value [16]byte

	_, _ = rand.Read(value[:])

	return hex.EncodeToString(value[:])
}
