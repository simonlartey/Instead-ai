package main

import (
	"context"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"strings"
	"time"

	"github.com/simonlartey/instead-ai/services/events/contract"
	"github.com/simonlartey/instead-ai/services/events/internal/ops"
	"github.com/simonlartey/instead-ai/services/events/internal/receive"
)

const shortestSecret = 32

func runServe(ctx context.Context, log *slog.Logger) error {
	secret := os.Getenv("EVENTS_SERVICE_SECRET")
	if len(secret) < shortestSecret || strings.HasPrefix(secret, "replace-with-") {
		return fmt.Errorf("set EVENTS_SERVICE_SECRET to a random value of at least %d characters", shortestSecret)
	}

	queueSize, err := number("EVENTS_QUEUE_SIZE", 1000)
	if err != nil {
		return err
	}

	rules, err := contract.Load()
	if err != nil {
		return err
	}

	events, err := openStore()
	if err != nil {
		return err
	}
	defer events.Close()

	metrics := &ops.Metrics{}
	receiver := receive.New(receive.Options{
		Secret:    secret,
		QueueSize: queueSize,
		BatchSize: 100,
		Linger:    10 * time.Millisecond,
		Writers:   2,
	}, rules, events, log, metrics)

	mux := http.NewServeMux()
	mux.Handle("POST /internal/events", receiver)
	ops.Handle(mux, log, metrics, ops.Check{Name: "database", Run: events.Ping})

	receiver.Start()
	log.Info("Receiving events.")
	err = ops.Serve(ctx, ops.NewServer(address(), mux), stopPatience)

	if err != nil && ctx.Err() != nil {
		// Some requests are still open. They were not told "accepted".
		return fmt.Errorf("stop: %w", err)
	}

	receiver.Finish()
	log.Info("Stopped. Every accepted event is saved.")

	return err
}
