import { expect, test } from "vitest";

import type { CheckedOffer, Evidence, Need } from "./api";
import {
  describeDemand,
  describeDistance,
  describeFit,
  describeProblems,
  describeSupply,
  describeTrend,
} from "./evidence";
import { EVIDENCE } from "./testing/server";

const found = EVIDENCE.opportunity;

function withSupply(
  kind: Evidence["kind"],
  supply: Partial<Evidence["supply"]>,
): Evidence {
  return { ...found, kind, supply: { ...found.supply, ...supply } };
}

test("a number that is too small is left out of the sentence", () => {
  const nobody = {
    asked: null,
    wrote: null,
    searched: null,
    found: null,
    not_found: null,
  };

  expect(describeDemand(found)).toBe(
    "60 or more people asked for this, 60 or more searched for it, and 60 " +
      "or more found nothing that fits.",
  );
  expect(
    describeDemand({ ...found, people_at_least: { ...nobody, wrote: 5 } }),
  ).toBe("5 or more people wrote about it.");
});

test.each([
  ["likely_gap", { offers: 1 }, "The only offer we know of does not fit."],
  ["likely_gap", { offers: 4 }, "None of the 4 offers we know of fits."],
  [
    "partly_covered",
    { cover: "far_away" },
    "Something fits, but only farther away.",
  ],
  [
    "partly_covered",
    { cover: "some_days", covered_weekdays: [3, 4] },
    "Something nearby fits, but only on Thursday and Friday.",
  ],
  [
    "said_no",
    { offers: 0, known_offers: 0 },
    "We don’t know of any offer here, which does not mean there is none.",
  ],
  [
    "said_no",
    { offers: 1, known_offers: 0 },
    "We know of 1 offer, but not enough to tell if it fits.",
  ],
  [
    "said_no",
    { offers: 3, known_offers: 2 },
    "Of the 3 offers we know of, 2 do not fit, and we can’t tell for 1.",
  ],
] as const)("%s with %o", (kind, supply, text) => {
  const changed = {
    ...supply,
    ...("covered_weekdays" in supply && {
      covered_weekdays: [...supply.covered_weekdays],
    }),
  } as Partial<Evidence["supply"]>;

  expect(describeSupply(withSupply(kind, changed))).toBe(text);
});

const NEED: Need = { ...found.need, needs: ["wifi"], need_labels: ["Wi-Fi"] };

function offer(
  problems: CheckedOffer["problems"],
  fits: CheckedOffer["fits"] = { 5: "no", 6: "no" },
): CheckedOffer {
  return {
    business: "Shop",
    is_yours: false,
    confirmed_on: null,
    distance_meters: 100,
    fits,
    problems,
  };
}

test("each reason has a sentence", () => {
  const no = (reason: string) => ({ answer: "no" as const, reason });
  const unknown = (reason: string) => ({ answer: "unknown" as const, reason });
  const read = (problems: CheckedOffer["problems"]) =>
    describeProblems(offer(problems), NEED);

  expect(
    read({
      available: no("confirmed"),
      wifi: no("confirmed"),
      price: no("over_budget"),
      open_5: no("closed"),
      open_6: no("open_too_short"),
    }),
  ).toEqual([
    "Not on offer now",
    "Does not have: Wi-Fi",
    "Costs more than $10",
    "Closed at this time on Saturday",
    "Open for too little of this time on Sunday",
  ]);
  expect(
    read({
      available: unknown("not_given"),
      wifi: unknown("not_given"),
      price: unknown("not_given"),
      open_5: unknown("not_given"),
      open_6: unknown("not_given"),
    }),
  ).toEqual([
    "Not known if it is on offer now",
    "Not known: Wi-Fi",
    "Price not known",
    "Opening hours not known",
  ]);
  // Everything about an old offer is old, which is said once.
  expect(
    read({
      available: unknown("old"),
      wifi: unknown("old"),
      price: unknown("old"),
      open_5: unknown("old"),
    }),
  ).toEqual([
    "Details confirmed too long ago",
    "Opening hours confirmed too long ago on Saturday",
  ]);
});

test("an offer can fit on some of the days", () => {
  expect(describeFit(offer({}, { 5: "yes", 6: "yes" }))).toBe("Fits");
  expect(describeFit(offer({}, { 5: "yes", 6: "no" }))).toBe(
    "Fits on Saturday",
  );
  expect(describeFit(offer({}, { 5: "no", 6: "unknown" }))).toBe("Not known");
  expect(describeFit(offer({}))).toBe("Does not fit");
});

test("distances and trends", () => {
  expect(describeDistance(100)).toBe("Less than 0.1 miles");
  expect(describeDistance(9000)).toBe("5.6 miles");

  for (const [direction, start] of [
    ["up", "Rising: last week was 40% above"],
    ["down", "Falling: last week was 40% below"],
    ["steady", "Steady"],
    ["not_enough_data", "Not enough data"],
  ] as const) {
    const change = direction === "down" ? -40 : 40;
    const trend = { direction, change_percent: change };
    expect(describeTrend({ ...found, trend })).toContain(start);
  }
});
