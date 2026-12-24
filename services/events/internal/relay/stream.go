package relay

import (
	"context"
	"errors"
	"strconv"
	"strings"
	"time"

	"github.com/redis/go-redis/v9"
	"github.com/redis/go-redis/v9/logging"

	"github.com/simonlartey/instead-ai/services/events/internal/store"
)

const (
	redisTimeout = 3 * time.Second
	// After this, the event itself has been deleted.
	eventLifetime = 30 * 24 * time.Hour
)

// RedisStream holds an ID and a version for each event, and nothing else.
//
// It is bounded without dropping work: entries leave only when every group of
// readers has confirmed them, or when their event no longer exists. At the
// limit the relay stops, and events wait in PostgreSQL.
type RedisStream struct {
	client *redis.Client
	name   string
	limit  int64
}

func OpenStream(url, name string, limit int64) (*RedisStream, error) {
	options, err := redis.ParseURL(url)
	if err != nil {
		// The cause can repeat the password.
		return nil, errors.New("the Redis address is not valid")
	}

	options.DialTimeout = redisTimeout
	options.ReadTimeout = redisTimeout
	options.WriteTimeout = redisTimeout
	// The relay has its own retries.
	options.MaxRetries = -1

	// Its messages are not JSON, and the relay logs each failure.
	logging.Disable()

	return &RedisStream{client: redis.NewClient(options), name: name, limit: limit}, nil
}

func (s *RedisStream) Close() error { return s.client.Close() }

func (s *RedisStream) Ping(ctx context.Context) error { return s.client.Ping(ctx).Err() }

func (s *RedisStream) Length(ctx context.Context) (int64, error) {
	return s.client.XLen(ctx, s.name).Result()
}

func (s *RedisStream) HasRoom(ctx context.Context) (bool, error) {
	length, err := s.Length(ctx)

	return length < s.limit, err
}

func (s *RedisStream) Send(ctx context.Context, entries []store.Entry) []error {
	pipeline := s.client.Pipeline()
	commands := make([]*redis.StringCmd, len(entries))

	for i, entry := range entries {
		commands[i] = pipeline.XAdd(ctx, &redis.XAddArgs{
			Stream: s.name,
			Values: []any{"event_id", entry.EventID, "schema_version", entry.SchemaVersion},
		})
	}

	// Each command also holds its own error.
	_, _ = pipeline.Exec(ctx)

	failures := make([]error, len(entries))
	for i, command := range commands {
		failures[i] = command.Err()
	}

	return failures
}

func (s *RedisStream) Tidy(ctx context.Context) error {
	now, err := s.client.Time(ctx).Result()
	if err != nil {
		return err
	}

	keepFrom := strconv.FormatInt(now.Add(-eventLifetime).UnixMilli(), 10) + "-0"

	confirmed, err := s.confirmedByAll(ctx)
	if err != nil {
		return err
	}

	if isEarlier(keepFrom, confirmed) {
		keepFrom = confirmed
	}

	return s.client.XTrimMinID(ctx, s.name, keepFrom).Err()
}

// confirmedByAll returns the first ID that a group of readers may still need,
// or "0-0" if there are no groups.
func (s *RedisStream) confirmedByAll(ctx context.Context) (string, error) {
	groups, err := s.client.XInfoGroups(ctx, s.name).Result()
	if err != nil {
		if strings.Contains(err.Error(), "no such key") {
			return "0-0", nil
		}

		return "", err
	}

	earliest := ""

	for _, group := range groups {
		needed := group.LastDeliveredID

		if group.Pending > 0 {
			pending, err := s.client.XPending(ctx, s.name, group.Name).Result()
			if err != nil {
				return "", err
			}

			if pending.Count > 0 {
				needed = pending.Lower
			}
		}

		if earliest == "" || isEarlier(needed, earliest) {
			earliest = needed
		}
	}

	if earliest == "" {
		return "0-0", nil
	}

	return earliest, nil
}

// isEarlier compares two stream IDs, such as 1700000000000-3.
func isEarlier(first, second string) bool {
	firstTime, firstNumber := splitID(first)
	secondTime, secondNumber := splitID(second)

	if firstTime != secondTime {
		return firstTime < secondTime
	}

	return firstNumber < secondNumber
}

func splitID(id string) (uint64, uint64) {
	left, right, _ := strings.Cut(id, "-")
	milliseconds, _ := strconv.ParseUint(left, 10, 64)
	number, _ := strconv.ParseUint(right, 10, 64)

	return milliseconds, number
}
