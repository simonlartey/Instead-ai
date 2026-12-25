import { expect, test } from "vitest";

import { describePrice, describeSpans, readPrice, writePrice } from "./words";

test.each([
  ["", null],
  ["  ", null],
  ["0", 0],
  ["12", 1200],
  ["$12", 1200],
  ["12.5", 1250],
  ["12.05", 1205],
  // Would be 1998.9999999999998 with a multiplication.
  ["19.99", 1999],
  ["100000", 10_000_000],
  ["100000.01", undefined],
  ["12.505", undefined],
  ["12,50", undefined],
  ["-1", undefined],
  ["1e3", undefined],
  ["ten", undefined],
])("the price %j is %j", (text, cents) => {
  expect(readPrice(text)).toBe(cents);
});

test("a price can be written and read again", () => {
  for (const cents of [null, 0, 5, 50, 1200, 1999, 10_000_000]) {
    expect(readPrice(writePrice(cents))).toBe(cents);
  }

  expect(describePrice(0)).toBe("Free");
});

test.each([
  [null, "Not known"],
  [[], "Closed"],
  [[{ opens: "09:05", closes: "12:00" }], "9:05 AM to 12 PM"],
  [[{ opens: "17:00", closes: "00:00" }], "5 PM to midnight"],
  [[{ opens: "00:00", closes: "00:00" }], "Open all day"],
  [[{ opens: "08:00", closes: "08:00" }], "8 AM for 24 hours"],
  [[{ opens: "20:00", closes: "01:30" }], "8 PM to 1:30 AM the next day"],
])("hours read like a sign on a door", (spans, words) => {
  expect(describeSpans(spans)).toBe(words);
});
