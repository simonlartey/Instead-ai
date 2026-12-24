// Package ops has what every command needs to be watched: logs, counters and
// health checks.
package ops

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"sync/atomic"
	"time"
)

const checkTimeout = 2 * time.Second

// NewLogger writes the same JSON fields as the Flask app.
func NewLogger(output io.Writer, name string) *slog.Logger {
	handler := slog.NewJSONHandler(output, &slog.HandlerOptions{
		ReplaceAttr: func(groups []string, attribute slog.Attr) slog.Attr {
			if len(groups) > 0 {
				return attribute
			}

			switch attribute.Key {
			case slog.TimeKey:
				return slog.String("time", attribute.Value.Time().UTC().Format("2006-01-02T15:04:05.000-07:00"))
			case slog.LevelKey:
				level := map[slog.Level]string{
					slog.LevelInfo:  "info",
					slog.LevelWarn:  "warning",
					slog.LevelError: "error",
				}[attribute.Value.Any().(slog.Level)]

				return slog.String("level", level)
			case slog.MessageKey:
				attribute.Key = "message"
			}

			return attribute
		},
	})

	return slog.New(handler).With("logger", name)
}

// Counter only goes up while the process runs.
type Counter struct {
	name, help string
	value      atomic.Int64
}

func (c *Counter) Add(count int) { c.value.Add(int64(count)) }
func (c *Counter) Value() int64  { return c.value.Load() }

// Gauge is read when someone asks for it.
type Gauge struct {
	Name, Help string
	Read       func(context.Context) (float64, error)
}

type Metrics struct {
	counters []*Counter
	gauges   []Gauge
}

func (m *Metrics) Counter(name, help string) *Counter {
	counter := &Counter{name: name, help: help}
	m.counters = append(m.counters, counter)

	return counter
}

func (m *Metrics) Gauge(gauge Gauge) { m.gauges = append(m.gauges, gauge) }

func (m *Metrics) serve(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := context.WithTimeout(r.Context(), checkTimeout)
	defer cancel()

	w.Header().Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")

	for _, counter := range m.counters {
		_, _ = fmt.Fprintf(w, "# HELP %[1]s %[2]s\n# TYPE %[1]s counter\n%[1]s %[3]d\n",
			counter.name, counter.help, counter.Value())
	}

	for _, gauge := range m.gauges {
		// A value that can't be read is left out, not shown as zero.
		if value, err := gauge.Read(ctx); err == nil {
			_, _ = fmt.Fprintf(w, "# HELP %[1]s %[2]s\n# TYPE %[1]s gauge\n%[1]s %[3]g\n",
				gauge.Name, gauge.Help, value)
		}
	}
}

// Check is one thing that must work before the command is ready.
type Check struct {
	Name string
	Run  func(context.Context) error
}

// Handle adds the health checks and the counters.
func Handle(mux *http.ServeMux, log *slog.Logger, metrics *Metrics, checks ...Check) {
	mux.HandleFunc("GET /health/live", func(w http.ResponseWriter, _ *http.Request) {
		Answer(w, http.StatusOK, "ok")
	})
	mux.HandleFunc("GET /health/ready", func(w http.ResponseWriter, r *http.Request) {
		ctx, cancel := context.WithTimeout(r.Context(), checkTimeout)
		defer cancel()

		for _, check := range checks {
			if err := check.Run(ctx); err != nil {
				log.Error("Not ready.", "check", check.Name)
				Answer(w, http.StatusServiceUnavailable, "not ready")

				return
			}
		}

		Answer(w, http.StatusOK, "ready")
	})
	mux.HandleFunc("GET /metrics", metrics.serve)
}

func Answer(w http.ResponseWriter, code int, status string) {
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(code)
	_ = json.NewEncoder(w).Encode(map[string]string{"status": status})
}

func NewServer(address string, handler http.Handler) *http.Server {
	return &http.Server{
		Addr:              address,
		Handler:           handler,
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      15 * time.Second,
		IdleTimeout:       60 * time.Second,
		MaxHeaderBytes:    16 << 10,
	}
}

// Serve runs until the context ends, then lets open requests finish.
func Serve(ctx context.Context, server *http.Server, patience time.Duration) error {
	failed := make(chan error, 1)

	go func() { failed <- server.ListenAndServe() }()

	select {
	case err := <-failed:
		return err
	case <-ctx.Done():
	}

	limited, cancel := context.WithTimeout(context.WithoutCancel(ctx), patience)
	defer cancel()

	err := server.Shutdown(limited)
	if served := <-failed; !errors.Is(served, http.ErrServerClosed) {
		err = errors.Join(err, served)
	}

	return err
}
