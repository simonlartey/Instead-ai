// How well the offers that we know of cover a category.

import type { CategoryDemand, Cover, WeekPart } from "../api";
import type { Fit } from "../own";
import { lowerFirst } from "../words";

export type Covered = "all" | "some_days" | "missing" | "unknown" | "no_needs";

/** Sum up the needs of a category. The worst one counts. */
export function sumCovers(counts: Record<Cover, number>): Covered {
  if (counts.none + counts.far_away > 0) {
    return "missing";
  }

  if (counts.unknown > 0) {
    return "unknown";
  }

  if (counts.some_days > 0) {
    return "some_days";
  }

  return counts.full > 0 ? "all" : "no_needs";
}

export const COVERED: Record<Covered, { name: string; fit: Fit }> = {
  all: { name: "Covered", fit: "yes" },
  some_days: { name: "Some days", fit: "part" },
  missing: { name: "Missing", fit: "no" },
  unknown: { name: "Not sure", fit: "unknown" },
  no_needs: { name: "No needs", fit: "yes" },
};

const SENTENCES: Record<Covered, string> = {
  all: "a shop we know of fits each need",
  some_days: "a shop we know of fits, but not on each day",
  missing: "at least one need has no shop nearby that fits",
  unknown: "a shop could fit, but its details are missing or old",
  no_needs: "too few people named what they need",
};

export function findCovers({ covers }: CategoryDemand) {
  return {
    weekdays: sumCovers(covers.weekdays),
    weekend: sumCovers(covers.weekend),
  } satisfies Record<WeekPart, Covered>;
}

export function describeCovers(category: CategoryDemand): string {
  const { weekdays, weekend } = findCovers(category);

  return weekdays === weekend
    ? `On all days, ${SENTENCES[weekdays]}.`
    : `On weekdays, ${SENTENCES[weekdays]}. On weekends, ${SENTENCES[weekend]}.`;
}

/** In a few words, where there is no room for two columns. */
export function nameCovers(category: CategoryDemand): string {
  const { weekdays, weekend } = findCovers(category);
  const [first, second] = [COVERED[weekdays].name, COVERED[weekend].name];

  return first === second
    ? `${first} on all days`
    : `${first} on weekdays, ${lowerFirst(second)} on weekends`;
}
