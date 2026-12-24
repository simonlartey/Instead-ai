// Package relay sends the IDs of saved events to a Redis Stream.
//
// An event is marked as sent only after Redis has it. If the relay stops in
// between, the event is sent again, so readers must expect repeats.
package relay

import (
	"context"
	"log/slog"
	"math/rand/v2"
	"time"

	"github.com/simonlartey/instead-ai/services/events/internal/ops"
	"github.com/simonlartey/instead-ai/services/events/internal/store"
)

const (
	workTimeout  = 10 * time.Second
	tidyInterval = time.Minute
)

// Outbox is the part of the store that this package needs.
type Outbox interface {
	Claim(context.Context, int, time.Duration) ([]store.Entry, error)
	MarkSent(context.Context, []string) error
	Release(context.Context, store.Entry, time.Duration) error
}

// Stream is where the IDs go.
type Stream interface {
	// HasRoom also reports whether the stream can be reached.
	HasRoom(context.Context) (bool, error)
	// Send returns one error, or nil, for each entry.
	Send(context.Context, []store.Entry) []error
	// Tidy removes entries that nobody needs.
	Tidy(context.Context) error
}

type Options struct {
	BatchSize int
	// Lease must be longer than one round of work.
	Lease time.Duration
	// Idle is the wait when there is nothing to send.
	Idle time.Duration
	// FirstDelay doubles with each failure in a row, up to LongestDelay.
	FirstDelay, LongestDelay time.Duration
}

type Relay struct {
	options Options
	outbox  Outbox
	stream  Stream
	log     *slog.Logger

	sent, retried, paused *ops.Counter
}

func New(options Options, outbox Outbox, stream Stream, log *slog.Logger, metrics *ops.Metrics) *Relay {
	return &Relay{
		options: options,
		outbox:  outbox,
		stream:  stream,
		log:     log,
		sent:    metrics.Counter("instead_relay_sent_total", "Events sent to the stream."),
		retried: metrics.Counter("instead_relay_retried_total", "Failed attempts that will be repeated."),
		paused:  metrics.Counter("instead_relay_paused_total", "Rounds that waited because the stream was full."),
	}
}

type outcome int

const (
	idle outcome = iota
	busy
	full
	failed
)

// Run works until the context ends. An outage only makes it wait longer.
func (r *Relay) Run(ctx context.Context) {
	var (
		failures int
		lastTidy time.Time
	)

	for ctx.Err() == nil {
		if time.Since(lastTidy) >= tidyInterval {
			r.tidy(ctx)
			lastTidy = time.Now()
		}

		switch r.round(ctx) {
		case busy:
			failures = 0
		case idle:
			failures = 0
			sleep(ctx, r.options.Idle)
		case full:
			// Tidy at once, because a reader may have made room.
			failures++
			lastTidy = time.Time{}
			sleep(ctx, r.delay(failures))
		case failed:
			failures++
			sleep(ctx, r.delay(failures))
		}
	}
}

func (r *Relay) round(parent context.Context) outcome {
	// A stop lets this round finish, so that fewer events are sent twice.
	ctx, cancel := context.WithTimeout(context.WithoutCancel(parent), workTimeout)
	defer cancel()

	// Nothing is claimed during an outage, so it costs no attempts.
	hasRoom, err := r.stream.HasRoom(ctx)
	if err != nil {
		r.log.Error("The stream can't be reached. Events wait in the database.")

		return failed
	}

	if !hasRoom {
		r.paused.Add(1)
		r.log.Warn("The stream is full. Events wait in the database.")

		return full
	}

	entries, err := r.outbox.Claim(ctx, r.options.BatchSize, r.options.Lease)
	if err != nil {
		r.log.Error("Waiting events could not be claimed.", "error", err.Error())

		return failed
	}

	if len(entries) == 0 {
		return idle
	}

	return r.deliver(ctx, entries)
}

func (r *Relay) deliver(ctx context.Context, entries []store.Entry) outcome {
	var (
		delivered   = make([]string, 0, len(entries))
		undelivered int
	)

	for i, err := range r.stream.Send(ctx, entries) {
		if err == nil {
			delivered = append(delivered, entries[i].EventID)
			continue
		}

		undelivered++

		// If this fails too, the lease ends by itself.
		if err := r.outbox.Release(ctx, entries[i], r.delay(entries[i].Attempts)); err != nil {
			r.log.Error("A claim was not released.", "error", err.Error())
		}
	}

	if undelivered > 0 {
		r.retried.Add(undelivered)
		r.log.Error("Events were not sent and will be tried again.", "count", undelivered)
	}

	if len(delivered) > 0 {
		r.sent.Add(len(delivered))

		if err := r.outbox.MarkSent(ctx, delivered); err != nil {
			r.log.Error("Sent events were not marked and will be sent again.",
				"error", err.Error(), "count", len(delivered))

			return failed
		}
	}

	if undelivered > 0 {
		return failed
	}

	return busy
}

func (r *Relay) tidy(parent context.Context) {
	ctx, cancel := context.WithTimeout(context.WithoutCancel(parent), workTimeout)
	defer cancel()

	if err := r.stream.Tidy(ctx); err != nil {
		r.log.Warn("The stream was not tidied.")
	}
}

// delay grows with each failure. Half of it is random, so that relays do not
// all come back at the same moment.
func (r *Relay) delay(failures int) time.Duration {
	longest := r.options.FirstDelay << min(max(failures-1, 0), 20)

	if longest <= 0 || longest > r.options.LongestDelay {
		longest = r.options.LongestDelay
	}

	return longest/2 + rand.N(longest/2+1)
}

func sleep(ctx context.Context, delay time.Duration) {
	timer := time.NewTimer(delay)
	defer timer.Stop()

	select {
	case <-ctx.Done():
	case <-timer.C:
	}
}
