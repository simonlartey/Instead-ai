import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import type { CategoryDemand, Cover } from "../api";
import { showOn } from "../testing/screen";
import { DEMAND, EVIDENCE, LIST, open, PAGE, serve } from "../testing/server";
import { describeCovers, nameCovers, sumCovers } from "./cover";

const PATH = "/businesses/1/demand";
const [FOOD] = DEMAND.categories as [CategoryDemand];
const NOTHING: Record<Cover, number> = {
  full: 0,
  some_days: 0,
  far_away: 0,
  none: 0,
  unknown: 0,
};

function readRows() {
  return within(screen.getByRole("region", { name: "Categories" }))
    .getAllByRole("link")
    .map((row) => row.textContent);
}

test("the categories are listed with the largest first", async () => {
  serve({});
  open("/1/opportunities");
  await userEvent.click(await screen.findByRole("link", { name: "Demand" }));

  await screen.findByRole("heading", { name: "Local demand" });
  expect(readRows()).toEqual([
    expect.stringMatching(/^Food and mealsNot sure on all daysSteady.*575\+/),
    expect.stringMatching(
      /^Place to study.*Covered on weekdays, missing on weekendsUp 24%.*315\+/,
    ),
    expect.stringMatching(/^Coffee and teaCovered on all days.*240\+/),
  ]);
  const details = within(
    screen.getByRole("complementary", { name: "Details" }),
  );
  details.getByRole("heading", { name: "Food and meals" });
  details.getByText(/It is the largest of 3 categories/);
  details.getByText(/^You sell this\. Price: from \$14\.50\./);
  expect(
    screen.getByRole("link", { name: "Market" }).getAttribute("aria-current"),
  ).toBe("page");
});

test("the chart is read week by week with all categories", async () => {
  serve({});
  open("/1/opportunities/demand");

  const [chart] = await screen.findAllByRole("img", {
    name: /^Food and meals\. Week from Oct 26: 505\+/,
  });
  chart?.focus();
  await userEvent.keyboard("{ArrowLeft}{ArrowLeft}");
  const [reading] = screen
    .getAllByRole("status")
    .filter((status) => status.textContent.startsWith("Week from"));
  expect(reading?.textContent).toBe(
    "Week from Dec 7" +
      "Food and meals585+Place to study or work260+Coffee and tea220+",
  );
});

test("a category names what is missing in it", async () => {
  showOn("phone");
  serve({
    [LIST]: PAGE,
    [`/businesses/1/opportunities/${PAGE.opportunities[1]?.id ?? ""}`]:
      EVIDENCE,
  });
  open("/1/opportunities/demand/meals");

  await userEvent.click(
    await screen.findByRole("link", { name: "Food and meals, late at night" }),
  );
  await screen.findByRole("heading", { name: "Evidence" });
});

test("a category that nobody knows is not found", async () => {
  serve({});
  open("/1/opportunities/demand/x");

  await screen.findByRole("heading", { name: "You can’t open this page" });
});

test("numbers that are too small, and no whole week", async () => {
  serve({
    [PATH]: {
      ...DEMAND,
      mondays: ["2026-12-14"],
      categories: [{ ...FOOD, signs_at_least: [null] }],
    },
  });
  const { unmount } = open("/1/opportunities/demand");
  await screen.findByRole("heading", { name: "Local demand" });
  expect(readRows()[0]).toMatch(/Under 5 last week$/);
  unmount();

  serve({ [PATH]: { ...DEMAND, mondays: [], categories: [] } });
  open("/1/opportunities/demand");
  await screen.findByRole("heading", { name: "Not enough data yet" });
});

test("the worst need of a category decides", () => {
  expect(sumCovers(NOTHING)).toBe("no_needs");
  expect(sumCovers({ ...NOTHING, full: 3 })).toBe("all");
  expect(sumCovers({ ...NOTHING, full: 3, some_days: 1 })).toBe("some_days");
  expect(sumCovers({ ...NOTHING, some_days: 1, unknown: 1 })).toBe("unknown");
  expect(sumCovers({ ...NOTHING, unknown: 2, far_away: 1 })).toBe("missing");

  const mixed = {
    ...FOOD,
    covers: { weekdays: { ...NOTHING, full: 1 }, weekend: NOTHING },
  };
  expect(nameCovers(mixed)).toBe("Covered on weekdays, no needs on weekends");
  expect(describeCovers(mixed)).toBe(
    "On weekdays, a shop we know of fits each need. On weekends, too few " +
      "people named what they need.",
  );
});

test("the page has no known accessibility problems", async () => {
  serve({});
  const { container } = open("/1/opportunities/demand");
  await screen.findByRole("heading", { name: "Local demand" });

  const { violations } = await axe.run(container, {
    // Colors need a real browser.
    rules: { "color-contrast": { enabled: false } },
  });
  expect(violations).toEqual([]);
});
