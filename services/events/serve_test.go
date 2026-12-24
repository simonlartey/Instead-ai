package main

import (
	"net/http"
	"strings"
	"syscall"
	"testing"

	"github.com/simonlartey/instead-ai/services/events/internal/testkit"
)

func TestTheServiceStartsWithoutItsDatabase(t *testing.T) {
	program := build(t)
	command := launch(t, program, []string{"serve"},
		"EVENTS_DATABASE_URL=postgresql://nobody@127.0.0.1:1/none",
		"EVENTS_SERVICE_SECRET="+strings.Repeat("s", shortestSecret))

	status := func(path string) int {
		request, err := http.NewRequestWithContext(t.Context(), http.MethodGet, "http://127.0.0.1:58099"+path, nil)
		if err != nil {
			t.Fatal(err)
		}

		response, err := http.DefaultClient.Do(request)
		if err != nil {
			return 0
		}
		_ = response.Body.Close()

		return response.StatusCode
	}

	testkit.Eventually(t, "it is live but not ready", func() bool {
		return status("/health/live") == 200 && status("/health/ready") == 503
	})

	if err := command.Process.Signal(syscall.SIGTERM); err != nil {
		t.Fatal(err)
	}
	if err := command.Wait(); err != nil {
		t.Fatalf("a normal stop failed: %v", err)
	}
}

func TestUnsafeServeSettingsStopTheStart(t *testing.T) {
	expectStop(t, map[string]unsafe{
		"no secret":         {[]string{"serve"}, []string{"EVENTS_SERVICE_SECRET="}},
		"a short secret":    {[]string{"serve"}, []string{"EVENTS_SERVICE_SECRET=short"}},
		"an example secret": {[]string{"serve"}, []string{"EVENTS_SERVICE_SECRET=replace-with-" + strings.Repeat("x", 40)}},
	})
}
