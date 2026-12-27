import { type SubmitEvent, useState } from "react";
import { Link } from "react-router";

import { type CatalogLocation, changeHours, type Span } from "../api";
import { useBusinessData } from "../BusinessData";
import { SaveProblem } from "../SaveProblem";
import { useSave } from "../useSave";
import { WEEKDAYS } from "../words";

// As on the server.
const MOST_SPANS = 4;
const EMPTY: Span = { opens: "", closes: "" };

interface SpecialDay {
  // A date can be empty or change, so it can't name the row.
  key: number;
  day: string;
  hours: Span[] | null;
}

interface Props {
  location: CatalogLocation;
  today: string;
  cancel: string;
  done: (message: string) => void;
  reload: () => void;
}

export function HoursForm(props: Props) {
  const { location, today, cancel, done, reload } = props;
  const { business } = useBusinessData();
  const [week, setWeek] = useState(location.hours.week);
  const [days, setDays] = useState<SpecialDay[]>(() =>
    location.hours.days.map((item, key) => ({ ...item, key })),
  );
  const [save, isSaving, error] = useSave();
  const monday = week[0] ?? null;

  function submit(event: SubmitEvent<HTMLFormElement>) {
    // The browser has already asked for each empty time and day.
    event.preventDefault();
    save(
      () =>
        changeHours(String(business.id), location, {
          week,
          days: days.map(({ day, hours }) => ({ day, hours: hours ?? [] })),
        }),
      () => {
        done("The opening hours were saved.");
      },
    );
  }

  function changeDay(key: number, change: Partial<SpecialDay>) {
    setDays(
      days.map((item) => (item.key === key ? { ...item, ...change } : item)),
    );
  }

  return (
    <form
      className="section panel-form"
      onSubmit={submit}
      aria-label="Edit opening hours"
    >
      <p className="muted">
        If you close after midnight, write the time of the next morning. From
        midnight to midnight means open all day.
      </p>
      {WEEKDAYS.map((name, weekday) => (
        <fieldset className="day-form" key={name}>
          <legend>{name}</legend>
          <Times
            name={name}
            hours={week[weekday] ?? null}
            canBeUnknown
            change={(hours) => {
              setWeek(week.map((old, i) => (i === weekday ? hours : old)));
            }}
          />
          {weekday === 0 && monday !== null && (
            <button
              type="button"
              className="button small"
              onClick={() => {
                setWeek(week.map(() => monday));
              }}
            >
              Use Monday for every day
            </button>
          )}
        </fieldset>
      ))}
      <div>
        <h3>Special days</h3>
        <p className="muted">Days that differ from the week, like holidays.</p>
      </div>
      {days.map(({ key, day, hours }, index) => {
        const name = `Special day ${index + 1}`;

        return (
          <fieldset className="day-form" key={key}>
            <legend>{name}</legend>
            <label>
              Date
              <input
                type="date"
                required
                min={today}
                value={day}
                onChange={(event) => {
                  changeDay(key, { day: event.target.value });
                }}
              />
            </label>
            <Times
              name={name}
              hours={hours}
              change={(changed) => {
                changeDay(key, { hours: changed });
              }}
            />
            <button
              type="button"
              className="link"
              aria-label={`Remove ${name.toLowerCase()}`}
              onClick={() => {
                setDays(days.filter((item) => item.key !== key));
              }}
            >
              Remove this day
            </button>
          </fieldset>
        );
      })}
      <p>
        <button
          type="button"
          className="button small"
          onClick={() => {
            const key = Math.max(-1, ...days.map((item) => item.key)) + 1;
            setDays([...days, { key, day: "", hours: [] }]);
          }}
        >
          Add a special day
        </button>
      </p>
      <SaveProblem error={error} reload={reload} />
      <div className="actions">
        <button type="submit" className="button primary" disabled={isSaving}>
          {isSaving ? "Saving…" : "Save hours"}
        </button>
        <Link className="button" to={cancel}>
          Cancel
        </Link>
      </div>
    </form>
  );
}

interface TimesProps {
  name: string;
  hours: Span[] | null;
  change: (hours: Span[] | null) => void;
  canBeUnknown?: boolean;
}

function Times(props: TimesProps) {
  const { name, hours, change, canBeUnknown } = props;
  const spans = hours ?? [];

  function changeSpan(index: number, part: Partial<Span>) {
    change(
      spans.map((span, i) => (i === index ? { ...span, ...part } : span)),
    );
  }

  return (
    <>
      <select
        aria-label={`${name}: open or closed`}
        value={hours === null ? "" : spans.length === 0 ? "closed" : "open"}
        onChange={({ target }) => {
          change(
            target.value === ""
              ? null
              : target.value === "open"
                ? [EMPTY]
                : [],
          );
        }}
      >
        {canBeUnknown && <option value="">Not known</option>}
        <option value="open">Open</option>
        <option value="closed">Closed</option>
      </select>
      {spans.map(({ opens, closes }, index) => (
        <div className="span" key={index}>
          <label>
            From
            <input
              type="time"
              required
              value={opens}
              onChange={(event) => {
                changeSpan(index, { opens: event.target.value });
              }}
            />
          </label>
          <label>
            Until
            <input
              type="time"
              required
              value={closes}
              onChange={(event) => {
                changeSpan(index, { closes: event.target.value });
              }}
            />
          </label>
          {spans.length > 1 && (
            <button
              type="button"
              className="link"
              aria-label={`${name}: remove time ${index + 1}`}
              onClick={() => {
                change(spans.filter((_, i) => i !== index));
              }}
            >
              Remove
            </button>
          )}
        </div>
      ))}
      {spans.length > 0 && spans.length < MOST_SPANS && (
        <button
          type="button"
          className="link"
          aria-label={`${name}: add another time`}
          onClick={() => {
            change([...spans, EMPTY]);
          }}
        >
          Add another time
        </button>
      )}
    </>
  );
}
