package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"testing"
	"time"

	"github.com/simonlartey/instead-ai/services/events/internal/testkit"
)

func build(t *testing.T) string {
	t.Helper()

	program := filepath.Join(t.TempDir(), "events")
	if output, err := exec.CommandContext(t.Context(), "go", "build", "-o", program, ".").CombinedOutput(); err != nil {
		t.Fatalf("%v: %s", err, output)
	}

	return program
}

func launch(t *testing.T, program string, arguments []string, settings ...string) *exec.Cmd {
	t.Helper()

	command := exec.CommandContext(t.Context(), program, arguments...)
	command.Env = append(os.Environ(),
		"EVENTS_DATABASE_URL="+testkit.ServiceURL(t),
		"EVENTS_REDIS_URL="+testkit.RedisURL(t),
		"EVENTS_STREAM="+testkit.Stream,
		"EVENTS_ADDRESS=127.0.0.1:58099",
	)
	command.Env = append(command.Env, settings...)

	if err := command.Start(); err != nil {
		t.Fatal(err)
	}

	return command
}

func TestKilledRelaysLoseNothing(t *testing.T) {
	owner, client := testkit.Database(t), testkit.Redis(t)
	program := build(t)

	const count = 5000

	testkit.AddWaiting(t, owner, count)

	for range 5 {
		before := client.XLen(t.Context(), testkit.Stream).Val()
		command := launch(t, program, []string{"relay"}, "EVENTS_LEASE_SECONDS=1")

		testkit.Eventually(t, "the relay sends", func() bool {
			return client.XLen(t.Context(), testkit.Stream).Val() > before
		})

		// No warning, as in a crash.
		if err := command.Process.Kill(); err != nil {
			t.Fatal(err)
		}
		_ = command.Wait()
	}

	if testkit.Count(t, owner, "SELECT count(*) FROM event_outbox WHERE sent_at IS NULL") == 0 {
		t.Fatal("the relays were not stopped halfway")
	}

	last := launch(t, program, []string{"relay"}, "EVENTS_LEASE_SECONDS=1")

	testkit.Eventually(t, "every event is sent", func() bool {
		return testkit.Count(t, owner, "SELECT count(*) FROM event_outbox WHERE sent_at IS NULL") == 0
	})

	if err := last.Process.Signal(syscall.SIGTERM); err != nil {
		t.Fatal(err)
	}
	if err := last.Wait(); err != nil {
		t.Fatalf("a normal stop failed: %v", err)
	}

	sent := testkit.Sent(t, client)
	total := 0

	for _, times := range sent {
		total += times
	}

	if len(sent) != count {
		t.Fatalf("%d of %d events were sent", len(sent), count)
	}

	t.Logf("%d events, %d sent more than once", count, total-count)
}

type unsafe struct {
	arguments []string
	settings  []string
}

func TestUnsafeSettingsStopTheStart(t *testing.T) {
	expectStop(t, map[string]unsafe{
		"an unknown command":     {[]string{"other"}, nil},
		"no database":            {[]string{"relay"}, []string{"EVENTS_DATABASE_URL="}},
		"a wrong Redis address":  {[]string{"relay"}, []string{"EVENTS_REDIS_URL=http://x"}},
		"a limit of zero":        {[]string{"relay"}, []string{"EVENTS_STREAM_LIMIT=0"}},
		"a resend without times": {[]string{"resend"}, nil},
		"a resend backwards":     {[]string{"resend", "--from", "2027-01-02T00:00:00Z", "--to", "2027-01-01T00:00:00Z"}, nil},
	})
}

func expectStop(t *testing.T, cases map[string]unsafe) {
	t.Helper()

	program := build(t)

	for name, test := range cases {
		t.Run(name, func(t *testing.T) {
			command := launch(t, program, test.arguments, test.settings...)
			timer := time.AfterFunc(5*time.Second, func() { _ = command.Process.Kill() })
			defer timer.Stop()

			var exit *exec.ExitError
			if err := command.Wait(); err == nil {
				t.Fatal("it ended without an error")
			} else if !asExit(err, &exit) || exit.ExitCode() < 1 {
				t.Fatalf("it did not stop by itself: %v", err)
			}
		})
	}
}

func asExit(err error, exit **exec.ExitError) bool {
	found, ok := err.(*exec.ExitError)
	*exit = found

	return ok
}
