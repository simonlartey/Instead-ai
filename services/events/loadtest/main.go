// The load test sends simulated events at a steady rate and reports how long
// the answers took. See services/events/README.md.
package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"slices"
	"sync"
	"time"

	"github.com/simonlartey/instead-ai/services/events/contract"
)

const people = 500

type result struct {
	// From when the event was due, so that a slow server can't hide waiting.
	took time.Duration
	code int
}

func main() {
	url := flag.String("url", "", "where to send events")
	rate := flag.Int("rate", 100, "events a second")
	duration := flag.Duration("duration", time.Minute, "how long to send")
	area := flag.Int("area", 1, "ID of an invented area")
	flag.Parse()

	if *url == "" || *rate < 1 {
		flag.Usage()
		os.Exit(2)
	}

	client := &http.Client{
		Timeout:   10 * time.Second,
		Transport: &http.Transport{MaxIdleConns: 1000, MaxIdleConnsPerHost: 1000},
	}
	secret := os.Getenv("EVENTS_SERVICE_SECRET")
	total := int(duration.Seconds() * float64(*rate))
	results := make([]result, total)
	started := time.Now()

	var sending sync.WaitGroup

	for number := range total {
		due := started.Add(time.Duration(number) * time.Second / time.Duration(*rate))
		time.Sleep(time.Until(due))
		sending.Go(func() {
			code := send(client, *url, secret, newEvent(number, int32(*area)))
			results[number] = result{time.Since(due), code}
		})
	}

	sending.Wait()
	report(results, time.Since(started))
}

func newEvent(number int, area int32) contract.Event {
	var id [16]byte

	_, _ = rand.Read(id[:])
	id[6] = id[6]&0x0f | 0x40
	id[8] = id[8]&0x3f | 0x80

	return contract.Event{
		ID:            fmt.Sprintf("%x-%x-%x-%x-%x", id[:4], id[4:6], id[6:8], id[8:10], id[10:]),
		SchemaVersion: 1,
		EventType:     contract.TypeSearch,
		Source:        contract.SourceSimulator,
		CommunityID:   area,
		PersonCode:    PersonCode(number % people),
		Category:      "meals",
		Currency:      "USD",
		Needs:         []string{"quiet"},
		OccurredAt:    time.Now().UTC().Truncate(time.Microsecond),
	}
}

// PersonCode is a code that no real key can be expected to make.
func PersonCode(number int) string { return fmt.Sprintf("%064x", number) }

func send(client *http.Client, url, secret string, event contract.Event) int {
	body, err := json.Marshal(event)
	if err != nil {
		return 0
	}

	request, err := http.NewRequestWithContext(context.Background(), http.MethodPost, url, bytes.NewReader(body))
	if err != nil {
		return 0
	}

	request.Header.Set("Authorization", "Bearer "+secret)
	request.Header.Set("Content-Type", "application/json")

	response, err := client.Do(request)
	if err != nil {
		return 0
	}
	defer func() { _ = response.Body.Close() }()

	_, _ = io.Copy(io.Discard, response.Body)

	return response.StatusCode
}

func report(results []result, elapsed time.Duration) {
	times := make([]time.Duration, 0, len(results))
	codes := map[int]int{}

	for _, item := range results {
		times = append(times, item.took)
		codes[item.code]++
	}

	slices.Sort(times)

	at := func(share float64) string {
		return fmt.Sprintf("%.1f ms", float64(times[int(share*float64(len(times)-1))].Microseconds())/1000)
	}

	fmt.Printf("sent %d in %.1f s, saved %d, errors %d %v\n",
		len(results), elapsed.Seconds(), codes[http.StatusCreated], len(results)-codes[http.StatusCreated], codes)
	fmt.Printf("50%% %s, 95%% %s, 99%% %s, slowest %s\n", at(0.5), at(0.95), at(0.99), at(1))
}
