package ops

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func get(t *testing.T, mux *http.ServeMux, path string) *httptest.ResponseRecorder {
	t.Helper()

	response := httptest.NewRecorder()
	mux.ServeHTTP(response, httptest.NewRequestWithContext(t.Context(), http.MethodGet, path, nil))

	return response
}

func TestHealthAndMetrics(t *testing.T) {
	var (
		log     bytes.Buffer
		problem error
	)

	metrics := &Metrics{}
	metrics.Counter("sent_total", "Sent.").Add(3)
	metrics.Gauge(Gauge{Name: "waiting", Help: "Waiting.", Read: func(context.Context) (float64, error) { return 2, problem }})

	mux := http.NewServeMux()
	Handle(mux, NewLogger(&log, "test"), metrics, Check{Name: "database", Run: func(context.Context) error { return problem }})

	if get(t, mux, "/health/ready").Code != 200 {
		t.Fatal("it should be ready")
	}

	if body := get(t, mux, "/metrics").Body.String(); !strings.Contains(body, "\nsent_total 3\n") || !strings.Contains(body, "\nwaiting 2\n") {
		t.Fatalf("the metrics are %s", body)
	}

	problem = errors.New("password=secret")

	if get(t, mux, "/health/ready").Code != 503 || get(t, mux, "/health/live").Code != 200 {
		t.Fatal("it should be live but not ready")
	}

	if strings.Contains(get(t, mux, "/metrics").Body.String(), "waiting") {
		t.Fatal("an unknown value is shown")
	}

	var entry map[string]string
	if err := json.Unmarshal(log.Bytes(), &entry); err != nil {
		t.Fatal(err)
	}

	if entry["level"] != "error" || entry["logger"] != "test" || entry["message"] != "Not ready." || entry["check"] != "database" || entry["time"] == "" {
		t.Fatalf("the log entry is %v", entry)
	}

	if strings.Contains(log.String(), "secret") {
		t.Fatal("the log has the cause")
	}
}
