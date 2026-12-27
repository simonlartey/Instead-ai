// One day as people live it: from 6 AM until 6 AM of the next morning. So a
// late night is one piece, both for a bar and for a night that is open late.

import type { HoursFacts, Span, TimeWindow, WeekPart } from "./api";

/** Hours since midnight. Those after 24 are on the next morning. */
export type Range = [from: number, to: number];

export const DAY: Range = [6, 30];

// As on the server.
export const WINDOWS: Record<TimeWindow, { name: string; hours: Range }> = {
  morning: { name: "Morning", hours: [6, 12] },
  afternoon: { name: "Afternoon", hours: [12, 17] },
  evening: { name: "Evening", hours: [17, 22] },
  late_night: { name: "Late night", hours: [22, 30] },
};

/** From 0 for Monday. */
export const DAYS_OF: Record<WeekPart, number[]> = {
  weekdays: [0, 1, 2, 3, 4],
  weekend: [5, 6],
};

/** How far along the day an hour is, in percent. */
export function placeHour(hour: number): number {
  const [from, to] = DAY;

  return (100 * (Math.min(Math.max(hour, from), to) - from)) / (to - from);
}

/**
 * Return when it is open on this day, and an empty list if it is closed.
 *
 * The hours before 6 AM belong to the night before. Null if they are not
 * known.
 */
export function findOpenHours(
  week: HoursFacts["week"],
  weekday: number,
): Range[] | null {
  const today = week[weekday] ?? null;

  if (today === null) {
    return null;
  }

  const nextMorning = (week[(weekday + 1) % 7] ?? [])
    .map(readSpan)
    .map(([from, to]): Range => [from + 24, to + 24]);

  return joinRanges(
    [...today.map(readSpan), ...nextMorning]
      .map(([from, to]): Range => [
        Math.max(from, DAY[0]),
        Math.min(to, DAY[1]),
      ])
      .filter(([from, to]) => to > from),
  );
}

export interface UsualHours {
  ranges: Range[];
  /** Or only on most of the days. */
  isEachDay: boolean;
}

/** The hours that most of these days have. Null if none of them is known. */
export function findUsualHours(
  week: HoursFacts["week"],
  weekdays: number[],
): UsualHours | null {
  const known = weekdays
    .map((weekday) => findOpenHours(week, weekday))
    .filter((ranges) => ranges !== null);
  const counts = new Map<string, number>();

  for (const ranges of known) {
    const key = JSON.stringify(ranges);
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }

  const [most] = [...counts].sort(([, a], [, b]) => b - a);

  return most === undefined
    ? null
    : {
        ranges: JSON.parse(most[0]) as Range[],
        isEachDay: most[1] === weekdays.length,
      };
}

export type HoursFit = "all" | "part" | "none" | "unknown";

/** Compare the hours of these days with the time that people ask for. */
export function fitWindow(
  week: HoursFacts["week"],
  weekdays: number[],
  window: TimeWindow,
): HoursFit {
  const [start, end] = WINDOWS[window].hours;
  const open = weekdays.map((weekday) =>
    findOpenHours(week, weekday)?.reduce(
      (sum, [from, to]) =>
        sum + Math.max(0, Math.min(to, end) - Math.max(from, start)),
      0,
    ),
  );

  if (open.every((hours) => hours === end - start)) {
    return "all";
  }

  // As on the server, less than an hour is no time to go there.
  if (open.some((hours) => hours !== undefined && hours >= 1)) {
    return "part";
  }

  return open.includes(undefined) ? "unknown" : "none";
}

/** Times such as 09:30. An end that is not after the start is the next day. */
function readSpan({ opens, closes }: Span): Range {
  const from = readTime(opens);
  const to = readTime(closes);

  return [from, to > from ? to : to + 24];
}

function readTime(time: string): number {
  const [hour = 0, minute = 0] = time.split(":").map(Number);

  return hour + minute / 60;
}

function joinRanges(ranges: Range[]): Range[] {
  const joined: Range[] = [];

  for (const [from, to] of ranges.sort(([a], [b]) => a - b)) {
    const last = joined.at(-1);

    if (last !== undefined && from <= last[1]) {
      last[1] = Math.max(last[1], to);
    } else {
      joined.push([from, to]);
    }
  }

  return joined;
}

export function describeHour(hour: number): string {
  const minutes = Math.round((hour % 24) * 60);
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;

  return (
    `${hours % 12 || 12}${rest === 0 ? "" : `:${String(rest).padStart(2, "0")}`} ` +
    (hours < 12 ? "AM" : "PM")
  );
}

export function describeRange([from, to]: Range): string {
  const start = describeHour(from);
  const end = describeHour(to);
  // As in "5 to 10 PM".
  const isShort = to - from < 12 && start.slice(-2) === end.slice(-2);

  return `${isShort ? start.slice(0, -3) : start} to ${end}`;
}

/** The hours in a sentence that starts with "You open". */
export function describeUsualHours(hours: UsualHours): string {
  const { ranges, isEachDay } = hours;
  const [first] = ranges;
  const text =
    first === undefined
      ? "closed"
      : ranges.length === 1 && first[0] === DAY[0] && first[1] === DAY[1]
        ? "all day"
        : ranges.map(describeRange).join(" and ");

  return isEachDay ? text : `${text} on most days`;
}
