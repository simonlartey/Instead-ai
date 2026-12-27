import type {
  AtLeast,
  Availability,
  Cover,
  Level,
  Need,
  Span,
} from "./api";

const NOT_ENOUGH = "Not enough data";
// In cents, as on the server.
const LARGEST_PRICE = 10_000_000;

/** The short form for a chart or a column of numbers. */
export function describeAtLeast(count: AtLeast, smallest: number): string {
  return count === null ? `Under ${smallest}` : `${count}+`;
}

export function describePeople(count: AtLeast): string {
  return count === null ? NOT_ENOUGH : `${count} or more`;
}

/** Everything about a need but its category. */
export function describeDetails(need: Need): string {
  return [
    need.week_part === "weekend" ? "On weekends" : "On weekdays",
    lowerFirst(need.time_window_label),
    lowerFirst(need.price_label),
    ...need.need_labels,
  ]
    .filter((part) => part !== null)
    .join(", ");
}

/** The first words of a category, for a chart. */
export function shorten(label: string): string {
  return label.split(/ and | or /)[0] ?? label;
}

export function listWords(words: string[]): string {
  return new Intl.ListFormat("en-US").format(words);
}

export function lowerFirst(text: string): string;
export function lowerFirst(text: string | null): string | null;
export function lowerFirst(text: string | null): string | null {
  return text && text.charAt(0).toLowerCase() + text.slice(1);
}

/** What is missing if a need is partly covered. */
export const LIMITS: Partial<Record<Cover, string>> = {
  far_away: "Only farther away",
  some_days: "Only on some days",
};

export const SURENESS: Record<Level, string> = {
  high: "High",
  medium: "Medium",
  low: "Low",
};

/** A day like "2026-12-22" has no time zone, so none may move it. */
export function describeDay(day: string): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    month: "long",
    day: "numeric",
    year: "numeric",
  });
}

/** Without the year, for the weeks of a chart. */
export function describeShortDay(day: string): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    month: "short",
    day: "numeric",
  });
}

export const AVAILABILITY: Record<Availability, string> = {
  available: "Yes",
  unavailable: "Not now",
  unknown: "Not known",
};

export function describePrice(cents: number | null): string {
  if (cents === null) {
    return "Not known";
  }

  return cents === 0 ? "Free" : `From $${writePrice(cents)}`;
}

/** The price of a limited offer, which is exact. */
export function describeExactPrice(cents: number | null): string {
  if (cents === null) {
    return "The price differs";
  }

  return cents === 0 ? "Free" : `$${writePrice(cents)}`;
}

/** Cents as somebody types them: 12 or 12.50. */
export function writePrice(cents: number | null): string {
  if (cents === null) {
    return "";
  }

  return cents % 100 === 0 ? String(cents / 100) : (cents / 100).toFixed(2);
}

/** Return cents, null if it is empty, and undefined if it is no price. */
export function readPrice(text: string): number | null | undefined {
  const typed = text.trim().replace(/^\$\s*/, "");

  if (typed === "") {
    return null;
  }

  const [, dollars, cents = ""] =
    /^(\d{1,6})(?:\.(\d{1,2}))?$/.exec(typed) ?? [];

  if (dollars === undefined) {
    return undefined;
  }

  const price = Number(dollars) * 100 + Number(cents.padEnd(2, "0"));

  return price <= LARGEST_PRICE ? price : undefined;
}

/** The day of a moment, where the reader is if no time zone is given. */
export function describeMoment(
  moment: string | null,
  timeZone?: string,
): string {
  return moment === null
    ? "Never"
    : new Date(moment).toLocaleDateString("en-US", {
        month: "long",
        day: "numeric",
        year: "numeric",
        timeZone,
      });
}

/** From Monday, as on the server. */
export const WEEKDAYS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

export function describeSpans(spans: Span[] | null): string {
  if (spans === null) {
    return "Not known";
  }

  return spans.length === 0 ? "Closed" : spans.map(describeSpan).join(", ");
}

function describeSpan({ opens, closes }: Span): string {
  if (opens === closes) {
    return opens === "00:00"
      ? "Open all day"
      : `${describeTime(opens)} for 24 hours`;
  }

  const end = describeTime(closes);

  // Both have the form 09:30, so they sort like times.
  return closes < opens && closes !== "00:00"
    ? `${describeTime(opens)} to ${end} the next day`
    : `${describeTime(opens)} to ${end}`;
}

function describeTime(time: string): string {
  if (time === "00:00") {
    return "midnight";
  }

  const [hour = 0, minute = 0] = time.split(":").map(Number);
  const minutes = minute === 0 ? "" : `:${String(minute).padStart(2, "0")}`;

  return `${hour % 12 || 12}${minutes} ${hour < 12 ? "AM" : "PM"}`;
}

/** The first letters of the first two words, for a picture. */
export function findInitials(name: string): string {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join("");
}
