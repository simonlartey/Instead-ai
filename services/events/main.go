// The events service receives measurements and relays saved events.
//
//	events serve    answers POST /internal/events
//	events relay    sends the IDs of saved events to Redis
//	events resend   makes events that were sent in a time range wait again
//	events check    asks the health check of a running command
package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"strings"
	"syscall"
	"time"

	"github.com/simonlartey/instead-ai/services/events/internal/ops"
	"github.com/simonlartey/instead-ai/services/events/internal/relay"
	"github.com/simonlartey/instead-ai/services/events/internal/store"
)

// Shorter than the 30 seconds that hosts usually give a process.
const stopPatience = 20 * time.Second

func main() {
	name := ""
	if len(os.Args) > 1 {
		name = os.Args[1]
	}

	commands := map[string]func(context.Context, *slog.Logger) error{
		"serve":  runServe,
		"relay":  runRelay,
		"resend": runResend,
		"check":  runCheck,
	}

	command, found := commands[name]
	if !found {
		fmt.Fprintln(os.Stderr, "Use one of: serve, relay, resend, check.")
		os.Exit(2)
	}

	log := ops.NewLogger(os.Stderr, "events."+name)
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)

	err := command(ctx, log)

	stop()

	if err != nil {
		log.Error("The command stopped.", "error", err.Error())
		os.Exit(1)
	}
}

func runRelay(ctx context.Context, log *slog.Logger) error {
	limit, err := number("EVENTS_STREAM_LIMIT", 100_000)
	if err != nil {
		return err
	}

	lease, err := number("EVENTS_LEASE_SECONDS", 30)
	if err != nil {
		return err
	}

	stream, err := relay.OpenStream(os.Getenv("EVENTS_REDIS_URL"), streamName(), int64(limit))
	if err != nil {
		return err
	}
	defer func() { _ = stream.Close() }()

	events, err := openStore()
	if err != nil {
		return err
	}
	defer events.Close()

	metrics := &ops.Metrics{}
	sender := relay.New(relay.Options{
		BatchSize:    100,
		Lease:        time.Duration(lease) * time.Second,
		Idle:         500 * time.Millisecond,
		FirstDelay:   500 * time.Millisecond,
		LongestDelay: 30 * time.Second,
	}, events, stream, log, metrics)

	metrics.Gauge(ops.Gauge{
		Name: "instead_relay_waiting",
		Help: "Saved events that were not sent yet.",
		Read: func(ctx context.Context) (float64, error) {
			waiting, _, err := events.Backlog(ctx)
			return float64(waiting), err
		},
	})
	metrics.Gauge(ops.Gauge{
		Name: "instead_relay_oldest_waiting_seconds",
		Help: "How long the oldest of them has waited.",
		Read: func(ctx context.Context) (float64, error) {
			_, age, err := events.Backlog(ctx)
			return age.Seconds(), err
		},
	})
	metrics.Gauge(ops.Gauge{
		Name: "instead_relay_stream_length",
		Help: "Entries in the stream.",
		Read: func(ctx context.Context) (float64, error) {
			length, err := stream.Length(ctx)
			return float64(length), err
		},
	})

	mux := http.NewServeMux()
	ops.Handle(mux, log, metrics,
		ops.Check{Name: "database", Run: events.Ping},
		ops.Check{Name: "redis", Run: stream.Ping},
	)

	// If the health server can't start, the relay stops too.
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()

	served := make(chan error, 1)

	go func() {
		served <- ops.Serve(ctx, ops.NewServer(address(), mux), stopPatience)
		cancel()
	}()

	log.Info("Relaying events.")
	sender.Run(ctx)
	log.Info("Stopped.")

	return <-served
}

func runResend(ctx context.Context, log *slog.Logger) error {
	flags := flag.NewFlagSet("resend", flag.ContinueOnError)
	fromText := flags.String("from", "", "events sent at or after this time, such as 2027-01-31T08:00:00Z")
	toText := flags.String("to", "", "events sent before this time (default: now)")

	if err := flags.Parse(os.Args[2:]); err != nil {
		return err
	}

	from, err := time.Parse(time.RFC3339, *fromText)
	if err != nil {
		return errors.New("give --from as a time such as 2027-01-31T08:00:00Z")
	}

	to := time.Now()
	if *toText != "" {
		if to, err = time.Parse(time.RFC3339, *toText); err != nil {
			return errors.New("give --to as a time such as 2027-01-31T09:00:00Z")
		}
	}

	if !from.Before(to) {
		return errors.New("--from must be before --to")
	}

	events, err := openStore()
	if err != nil {
		return err
	}
	defer events.Close()

	count, err := events.Resend(ctx, from, to)
	if err != nil {
		return err
	}

	log.Info("These events will be sent again.", "count", count)

	return nil
}

// runCheck is for containers, which have no shell or curl.
func runCheck(ctx context.Context, _ *slog.Logger) error {
	ctx, cancel := context.WithTimeout(ctx, 4*time.Second)
	defer cancel()

	_, port, _ := strings.Cut(address(), ":")

	request, err := http.NewRequestWithContext(ctx, http.MethodGet, "http://127.0.0.1:"+port+"/health/ready", nil)
	if err != nil {
		return err
	}

	response, err := http.DefaultClient.Do(request)
	if err != nil {
		return err
	}
	defer func() { _ = response.Body.Close() }()

	if response.StatusCode != http.StatusOK {
		return errors.New("not ready")
	}

	return nil
}

func openStore() (*store.Store, error) {
	url := os.Getenv("EVENTS_DATABASE_URL")
	if url == "" {
		return nil, errors.New("set EVENTS_DATABASE_URL")
	}

	return store.Open(url, 4)
}

func address() string {
	if value := os.Getenv("EVENTS_ADDRESS"); value != "" {
		return value
	}

	return ":8080"
}

func streamName() string {
	if value := os.Getenv("EVENTS_STREAM"); value != "" {
		return value
	}

	return "instead:events"
}

func number(name string, usual int) (int, error) {
	text := os.Getenv(name)
	if text == "" {
		return usual, nil
	}

	value, err := strconv.Atoi(text)
	if err != nil || value < 1 {
		return 0, fmt.Errorf("%s must be a whole number above 0", name)
	}

	return value, nil
}
