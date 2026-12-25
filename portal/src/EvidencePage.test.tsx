import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import { EVIDENCE, open, PAGE, serve } from "./testing/server";

const LIST = "/businesses/1/opportunities";
const ONE = `${LIST}/${EVIDENCE.opportunity.id}`;
const ADDRESS = `/1/opportunities/${EVIDENCE.opportunity.id}`;

function readTable(heading: string) {
  const section = screen.getByRole("heading", { name: heading }).parentElement;

  return within(section ?? document.body)
    .getAllByRole("row")
    .map((row) => [...row.children].map((cell) => cell.textContent));
}

test("the page starts with a sentence and shows what it rests on", async () => {
  serve({ [ONE]: EVIDENCE });
  open(ADDRESS);

  await screen.findByRole("heading", { level: 1, name: "Food and meals" });
  screen.getByText(/^60 or more people asked for this.*we can’t tell for 1\.$/);
  screen.getByText(/It is not a forecast of sales/);
  screen.getByText(/nobody can\s+confirm an interest yet/);
  screen.getByText("Fewer than three offers have clear answers.");

  expect(readTable("Offers we compared")[1]).toEqual([
    "Invented Noodle BarYour business",
    "Does not fit",
    "Closed at this timeCosts more than $10",
    "0.2 miles",
    "December 15, 2026",
  ]);
  expect(readTable("Score: 98 of 100").slice(1)).toEqual([
    expect.arrayContaining(["Demand", "96 of 100", "54%"]) as string[],
    expect.arrayContaining(["Not found", "100 of 100", "46%"]) as string[],
    expect.arrayContaining(["Trend", "Not enough data", "Left out"]),
  ]);
  expect(readTable("Week by week")).toContainEqual([
    "December 14, 2026",
    "575 or more",
  ]);
  expect(readTable("Related wishes in people’s own words")[1]).toEqual([
    "Food and meals: ramen, late",
    "10 or more",
  ]);
});

test("parts without data are left out", async () => {
  const opportunity = {
    ...EVIDENCE.opportunity,
    doubts: [],
    related_groups: [],
    weeks: [],
    supply: {
      ...EVIDENCE.opportunity.supply,
      offers: 0,
      known_offers: 0,
      checked: [],
    },
  };
  serve({ [ONE]: { ...EVIDENCE, is_old: true, opportunity } });
  open(ADDRESS);

  await screen.findByText("This is not up to date.");
  screen.getByText("We found no reason to doubt it.");
  screen.getByText(/^None\. We don’t know of any offer/);
  screen.getByText(/^Not enough data to say if it is rising/);
  expect(screen.getAllByRole("table")).toHaveLength(1);
  expect(screen.queryByText(/own words/)).toBeNull();
});

test("the way back keeps the filters", async () => {
  const [first] = PAGE.opportunities;
  const filtered = `${LIST}?category=personal_care`;
  const asked = serve({
    [filtered]: PAGE,
    [`${LIST}/${first?.id ?? ""}`]: EVIDENCE,
  });
  open("/1/opportunities?category=personal_care");

  await userEvent.click(
    await screen.findByRole("link", { name: "Personal care" }),
  );
  const back = await screen.findByRole("link", { name: "All needs" });
  expect(document.activeElement).toBe(screen.getByRole("main"));
  await userEvent.click(back);
  await screen.findByText("2 needs");
  expect(asked.at(-1)).toBe(filtered);
});

test("a need that is gone, or of another business, is not found", async () => {
  serve({});
  open(ADDRESS);

  await screen.findByRole("heading", { name: "You can’t open this page" });
  expect(
    screen.getByRole("link", { name: "All needs" }).getAttribute("href"),
  ).toBe("/1/opportunities");
});

test("the page has no known accessibility problems", async () => {
  serve({ [ONE]: EVIDENCE });
  const { container } = open(ADDRESS);
  await screen.findByRole("heading", { level: 1 });

  const { violations } = await axe.run(container, {
    // Colors need a real browser.
    rules: { "color-contrast": { enabled: false } },
  });
  expect(violations).toEqual([]);
});
