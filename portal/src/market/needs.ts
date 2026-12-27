// The needs of the area, as the market sorts and groups them.

import type { Need, Opportunity, TimeWindow, WeekPart } from "../api";
import { describeRange, WINDOWS } from "../day";
import { lowerFirst } from "../words";

export const WEEK_PARTS: Record<WeekPart, string> = {
  weekdays: "Weekdays",
  weekend: "Weekends",
};

/** The same need on weekdays and on weekends. */
export type NeedGroup = [Opportunity, ...Opportunity[]];

function isSame(a: Need, b: Need): boolean {
  return (
    a.category === b.category &&
    a.time_window === b.time_window &&
    a.max_price_cents === b.max_price_cents &&
    a.needs.join() === b.needs.join()
  );
}

/** Put both parts of the week together, in the order of the list. */
export function groupNeeds(list: Opportunity[]): NeedGroup[] {
  const groups: NeedGroup[] = [];

  for (const item of list) {
    const group = groups.find(([first]) => isSame(first.need, item.need));

    if (group === undefined) {
      groups.push([item]);
    } else {
      group.push(item);
    }
  }

  return groups;
}

export function findGroup(
  list: Opportunity[],
  { need }: Opportunity,
): Opportunity[] {
  return list.filter((item) => isSame(item.need, need));
}

/** Zero if they are too few to be shown. */
export function countMissing(item: Opportunity): number {
  return item.people_at_least.not_found ?? 0;
}

const SURE = { high: 2, medium: 1, low: 0 };

export const SORTS = {
  people: {
    name: "Most people",
    compare: (a: Opportunity, b: Opportunity) =>
      countMissing(b) - countMissing(a) || b.score - a.score,
  },
  score: {
    name: "Score",
    compare: (a: Opportunity, b: Opportunity) => b.score - a.score,
  },
  certainty: {
    name: "Certainty",
    compare: (a: Opportunity, b: Opportunity) =>
      SURE[b.sureness] - SURE[a.sureness] || countMissing(b) - countMissing(a),
  },
};

export type Sort = keyof typeof SORTS;

/** A time that people name, or `any` if they name none. */
export type Time = TimeWindow | "any";

/** One field of the time map, such as `weekend.late_night`. */
export type Slot = `${WeekPart}.${Time}`;

export function findSlot({ need }: Opportunity): Slot {
  return `${need.week_part}.${need.time_window ?? "any"}`;
}

const PHRASES: Record<TimeWindow, string> = {
  morning: "in the morning",
  afternoon: "in the afternoon",
  evening: "in the evening",
  late_night: "late at night",
};

export function nameTime(window: TimeWindow): string {
  return PHRASES[window];
}

export function nameNeed(need: Need): string {
  return need.time_window === null
    ? need.category_label
    : `${need.category_label}, ${nameTime(need.time_window)}`;
}

/** All but the category and the days, for a row that has them already. */
export function describeWish(need: Need): string {
  return [
    need.time_window === null ? "Any time" : WINDOWS[need.time_window].name,
    lowerFirst(need.price_label),
    ...need.need_labels,
  ]
    .filter((part) => part !== null)
    .join(", ");
}

/** The days, the hours and all else that a name leaves out. */
export function describeTerms(need: Need): string {
  return [
    WEEK_PARTS[need.week_part],
    need.time_window === null
      ? "any time"
      : describeRange(WINDOWS[need.time_window].hours),
    lowerFirst(need.price_label),
    ...need.need_labels,
  ]
    .filter((part) => part !== null)
    .join(", ");
}
