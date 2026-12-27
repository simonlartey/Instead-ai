// The small drawings that stand for people, hours, prices and answers. A
// screen reader gets the same from the text beside each of them.

import type { Level, Trend } from "../api";
import { type Range, DAY, placeHour } from "../day";
import { Icon } from "../Icon";
import type { Fit } from "../own";
import { SURENESS, writePrice } from "../words";

// With more, a segment would be too thin to be seen.
const MOST_SEGMENTS = 30;

interface PeopleProps {
  count: number;
  /** The end of the bar. */
  most: number;
  /** One segment stands for this many people. */
  step: number;
  isMissing?: boolean;
}

/** People as a bar in steps, because no number of them is exact. */
export function PeopleBar({ count, most, step, isMissing }: PeopleProps) {
  const segments =
    count > 0 && most / step > MOST_SEGMENTS ? 1 : Math.floor(count / step);

  return (
    <span
      className={isMissing ? "people-bar is-missing" : "people-bar"}
      aria-hidden="true"
    >
      <span style={{ width: `${(100 * count) / most}%` }}>
        {Array.from({ length: segments }, (_, index) => (
          <i key={index} />
        ))}
      </span>
    </span>
  );
}

/** The space on the day from one hour to another. */
export function spanStyle([from, to]: Range) {
  return { left: `${placeHour(from)}%`, right: `${100 - placeHour(to)}%` };
}

interface TrackProps {
  /** Null if they are not known. */
  open: Range[] | null;
  /** The time that people ask for. */
  wanted?: Range | undefined;
}

/** One day with the opening hours, and the time that people ask for. */
export function DayTrack({ open, wanted }: TrackProps) {
  return (
    <div className="track" aria-hidden="true">
      <DayLines />
      <OpenHours ranges={open} />
      {wanted && <i className="wanted" style={spanStyle(wanted)} />}
    </div>
  );
}

export function DayLines() {
  return [12, 18, 24].map((hour) => (
    <i key={hour} className="line" style={{ left: `${placeHour(hour)}%` }} />
  ));
}

export function OpenHours({ ranges }: { ranges: Range[] | null }) {
  return ranges?.map((range) => (
    <i key={range[0]} className="open-hours" style={spanStyle(range)} />
  ));
}

const HOURS: [number, string][] = [
  [DAY[0], "6 AM"],
  [12, "Noon"],
  [18, "6 PM"],
  [24, "Midnight"],
  [DAY[1], "6 AM"],
];

export function DayTicks() {
  return (
    <div className="ticks" aria-hidden="true">
      {HOURS.map(([hour, name]) => (
        <span key={hour} style={{ left: `${placeHour(hour)}%` }}>
          {name}
        </span>
      ))}
    </div>
  );
}

interface PriceProps {
  /** What people pay at most, in cents. */
  limit: number;
  own: number | null;
}

/** The own price on the scale of what people pay. */
export function PriceScale({ limit, own }: PriceProps) {
  const end = Math.max(2 * limit, Math.ceil((own ?? 0) / 1000) * 1000, 1000);
  const place = (cents: number) => `${(100 * cents) / end}%`;

  return (
    <div className="price-scale" aria-hidden="true">
      <div className="track">
        <i className="wanted" style={{ left: 0, width: place(limit) }} />
        {own !== null && <i className="pin" style={{ left: place(own) }} />}
      </div>
      <div className="ticks">
        <span style={{ left: 0 }}>$0</span>
        <span style={{ left: place(limit) }}>${writePrice(limit)}</span>
        <span style={{ left: "100%" }}>${writePrice(end)}</span>
      </div>
    </div>
  );
}

const FIT_ICONS: Record<Fit, "ok" | "no" | "ask"> = {
  yes: "ok",
  part: "ask",
  no: "no",
  unknown: "ask",
};

/** An answer in a few words, with a picture that is easy to find. */
export function Verdict({ fit, children }: { fit: Fit; children: string }) {
  return (
    <span className={`verdict is-${fit}`}>
      <Icon name={FIT_ICONS[fit]} />
      {children}
    </span>
  );
}

const BARS: Record<Level, number> = { low: 1, medium: 2, high: 3 };

export function Certainty({ level }: { level: Level }) {
  return (
    <span className="certainty">
      <span aria-hidden="true">
        {[1, 2, 3].map((bar) => (
          <i key={bar} className={bar <= BARS[level] ? "is-on" : undefined} />
        ))}
      </span>
      {SURENESS[level]} certainty
    </span>
  );
}

/** Up or down against the weeks before. Nothing is said without enough data. */
export function Change({ trend }: { trend: Trend }) {
  const { direction, change_percent: change } = trend;

  if (direction === "not_enough_data") {
    return <span className="change">Too early to say</span>;
  }

  if (direction === "steady" || change === null) {
    return <span className="change">Steady</span>;
  }

  return (
    <span className="change is-clear">
      <Icon name={direction === "up" ? "up" : "down_right"} />
      {direction === "up" ? "Up" : "Down"} {Math.abs(change)}%
    </span>
  );
}

interface PlacesProps {
  places: number;
  claimed: number;
  came: number;
}

/** The places of an offer: claimed in steel, and used in white. */
export function PlacesBar({ places, claimed, came }: PlacesProps) {
  const share = (count: number) => `${Math.min(100, (100 * count) / places)}%`;

  return (
    <span className="places-bar" aria-hidden="true">
      <i style={{ width: share(claimed) }} />
      <i style={{ width: share(came) }} />
    </span>
  );
}
