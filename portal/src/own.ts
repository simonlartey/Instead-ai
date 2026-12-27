// What this business has, to be compared with what people look for.

import type {
  CatalogLocation,
  CatalogOffer,
  CatalogPage,
  HoursFacts,
  Need,
} from "./api";
import { DAYS_OF, fitWindow, type HoursFit } from "./day";

export interface OwnItem {
  offer: CatalogOffer;
  location: CatalogLocation;
}

/**
 * Return what the business sells in this category, the cheapest first.
 *
 * What is too old to count comes last, because it may be wrong.
 */
export function findOwnItem(
  catalog: CatalogPage | null,
  category: string,
): OwnItem | undefined {
  return (catalog?.locations ?? [])
    .flatMap((location) =>
      location.offers.map((offer): OwnItem => ({ offer, location })),
    )
    .filter(({ offer }) => offer.category === category)
    .sort(
      (a, b) =>
        Number(b.offer.is_known) - Number(a.offer.is_known) ||
        (a.offer.price_cents ?? Infinity) - (b.offer.price_cents ?? Infinity),
    )[0];
}

export function listOwnCategories(catalog: CatalogPage | null): Set<string> {
  return new Set(
    catalog?.locations.flatMap(({ offers }) =>
      offers.map(({ category }) => category),
    ),
  );
}

/** The hours for the whole business. Null if they are not known. */
export function findOwnWeek(
  catalog: CatalogPage | null,
): HoursFacts["week"] | null {
  return (
    catalog?.locations.find(({ hours }) => hours.is_known)?.hours.week ?? null
  );
}

export type Fit = "yes" | "part" | "no" | "unknown";

/** A price that people pay, or a price that is not known. */
export function fitPrice(price: number | null, limit: number): Fit {
  return price === null ? "unknown" : price <= limit ? "yes" : "no";
}

const HOURS_FIT: Record<HoursFit, Fit> = {
  all: "yes",
  part: "part",
  none: "no",
  unknown: "unknown",
};

/** Yes also for a need without a time. */
export function fitHours(week: HoursFacts["week"] | null, need: Need): Fit {
  if (need.time_window === null) {
    return "yes";
  }

  return week === null
    ? "unknown"
    : HOURS_FIT[fitWindow(week, DAYS_OF[need.week_part], need.time_window)];
}
