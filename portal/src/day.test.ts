import { expect, test } from "vitest";

import type { Span, TimeWindow } from "./api";
import {
  DAYS_OF,
  describeRange,
  describeUsualHours,
  findOpenHours,
  findUsualHours,
  fitWindow,
  type HoursFit,
  placeHour,
} from "./day";

const LUNCH: Span[] = [{ opens: "11:30", closes: "22:00" }];
const NIGHT: Span[] = [{ opens: "18:00", closes: "02:00" }];
const EARLY: Span[] = [{ opens: "05:00", closes: "12:00" }];
const ALWAYS: Span[] = [{ opens: "00:00", closes: "00:00" }];

function every(spans: Span[] | null) {
  return Array.from({ length: 7 }, () => spans);
}

test("a day goes on until 6 AM of the next morning", () => {
  expect(findOpenHours(every(LUNCH), 0)).toEqual([[11.5, 22]]);
  expect(findOpenHours(every(NIGHT), 0)).toEqual([[18, 26]]);
  // The hour before 6 AM belongs to the night before.
  expect(findOpenHours(every(EARLY), 0)).toEqual([
    [6, 12],
    [29, 30],
  ]);
  // Midnight does not cut it in two.
  expect(findOpenHours(every(ALWAYS), 0)).toEqual([[6, 30]]);
  expect(findOpenHours(every([]), 0)).toEqual([]);
  expect(findOpenHours(every(null), 0)).toBeNull();
});

test("Sunday night goes on into Monday", () => {
  const week = [EARLY, [], [], [], [], [], LUNCH];

  expect(findOpenHours(week, 6)).toEqual([
    [11.5, 22],
    [29, 30],
  ]);
});

test("the usual hours are those of most days", () => {
  const week = [LUNCH, LUNCH, LUNCH, NIGHT, null, [], []];
  const weekdays = findUsualHours(week, DAYS_OF.weekdays);
  const weekend = findUsualHours(week, DAYS_OF.weekend);

  expect(weekdays && describeUsualHours(weekdays)).toBe(
    "11:30 AM to 10 PM on most days",
  );
  expect(weekend && describeUsualHours(weekend)).toBe("closed");
  expect(findUsualHours(every(null), DAYS_OF.weekend)).toBeNull();

  const always = findUsualHours(every(ALWAYS), DAYS_OF.weekend);
  expect(always && describeUsualHours(always)).toBe("all day");
});

test.each([
  ["all", every(LUNCH), "evening"],
  ["part", every(EARLY), "late_night"],
  ["none", every(LUNCH), "late_night"],
  ["part", every(NIGHT), "late_night"],
  // Half an hour is not enough to go there.
  ["none", every([{ opens: "11:30", closes: "12:00" }]), "morning"],
  ["unknown", every(null), "evening"],
  // One day is enough, whatever the others are.
  ["part", [LUNCH, null, null, null, null, null, null], "evening"],
  ["unknown", [[], null, null, null, null, null, null], "evening"],
] satisfies [HoursFit, (Span[] | null)[], TimeWindow][])("hours that fit: %s", (fit, week, window) => {
  expect(fitWindow(week, DAYS_OF.weekdays, window)).toBe(fit);
});

test("times are short and have a place on the day", () => {
  expect(describeRange([17, 22])).toBe("5 to 10 PM");
  expect(describeRange([22, 30])).toBe("10 PM to 6 AM");
  expect(describeRange([9.5, 24])).toBe("9:30 AM to 12 AM");
  expect([6, 18, 30, 31].map(placeHour)).toEqual([0, 50, 100, 100]);
});
