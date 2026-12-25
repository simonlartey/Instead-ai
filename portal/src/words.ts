import type { AtLeast, Cover, Direction, Kind, Level, Need } from "./api";

const NOT_ENOUGH = "Not enough data";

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

function lowerFirst(text: string | null): string | null {
  return text && text.charAt(0).toLowerCase() + text.slice(1);
}

/** The parts of the list, in the order in which the server sorts it. */
export const KINDS: Record<Kind, string> = {
  likely_gap: "Nothing we know of fits",
  partly_covered: "Partly covered",
  said_no: "People found nothing, but we don’t know every offer",
};

/** What is missing if a need is partly covered. */
export const LIMITS: Partial<Record<Cover, string>> = {
  far_away: "Only farther away",
  some_days: "Only on some days",
};

export const TRENDS: Record<Direction, string> = {
  up: "Rising",
  down: "Falling",
  steady: "Steady",
  not_enough_data: NOT_ENOUGH,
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
