// The first sentence of the home page. It only says what the numbers show.

import type { CatalogPage, Need, Opportunity } from "../api";
import { DAYS_OF, describeHour, findUsualHours, WINDOWS } from "../day";
import { nameTime, SORTS } from "../market/needs";
import { findOwnItem, fitHours, fitPrice, type OwnItem } from "../own";
import { lowerFirst, writePrice } from "../words";

const THINGS: Partial<Record<string, string>> = {
  meals: "food",
  coffee: "coffee",
  study_space: "a place to study",
  sports: "sports",
  entertainment: "something to do",
  transport: "a way to get around",
};

/** The largest need in what the business sells, or else in the whole area. */
export function findMainNeed(
  needs: Opportunity[],
  catalog: CatalogPage | null,
): Opportunity | undefined {
  const sorted = [...needs].sort(SORTS.people.compare);

  return (
    sorted.find(({ need }) => findOwnItem(catalog, need.category)) ?? sorted[0]
  );
}

export function describeMain(
  { need }: Opportunity,
  catalog: CatalogPage | null,
): string {
  const thing = THINGS[need.category] ?? lowerFirst(need.category_label);
  const time = need.time_window === null ? "" : ` ${nameTime(need.time_window)}`;
  const own = findOwnItem(catalog, need.category);

  if (own === undefined) {
    return `People look for ${thing}${time} and find nothing`;
  }

  return `People look for ${thing}${compare(need, own, time)}`;
}

/** The first thing that keeps the business from meeting the need. */
function compare(need: Need, { offer, location }: OwnItem, time: string) {
  const week = location.hours.is_known ? location.hours.week : null;

  if (need.time_window !== null && week !== null) {
    const [start, end] = WINDOWS[need.time_window].hours;
    const ranges =
      findUsualHours(week, DAYS_OF[need.week_part])?.ranges ?? [];
    const fit = fitHours(week, need);

    if (fit === "no") {
      const closes = ranges.at(-1)?.[1];
      const opens = ranges[0]?.[0];

      return closes !== undefined && closes <= start
        ? ` after you close at ${describeHour(closes)}`
        : opens !== undefined && opens >= end
          ? ` before you open at ${describeHour(opens)}`
          : `${time}, and you are closed`;
    }

    if (fit === "part") {
      return `${time}, and you are open for part of it`;
    }
  }

  const { price_cents: price } = offer;
  const limit = need.max_price_cents;

  if (price !== null && limit !== null && fitPrice(price, limit) === "no") {
    return `${time}, and your price is $${writePrice(price - limit)} too high`;
  }

  return `${time} and don’t find it`;
}
