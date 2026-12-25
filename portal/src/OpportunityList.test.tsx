import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import { open, PAGE, serve } from "./testing/server";

const LIST = "/businesses/1/opportunities";
const NOTHING = { ...PAGE, total: 0, opportunities: [] };

function readRows() {
  return screen
    .getAllByRole("row")
    .map((row) => [...row.children].map((cell) => cell.textContent));
}

test("the table keeps the order and names each part", async () => {
  serve({ [LIST]: PAGE });
  open("/1/opportunities");
  await screen.findByText("2 needs");

  expect(readRows()).toEqual([
    ["Need", "Asked for it", "Found nothing", "Trend", "How sure", "Score"],
    ["Nothing we know of fits"],
    [
      "Personal careOn weekdays, up to $35",
      "40 or more",
      "50 or more",
      "Not enough data",
      "Medium",
      "95",
    ],
    ["Partly covered"],
    [
      "Food and mealsOn weekends, late night (10 PM to 6 AM), up to $10, " +
        "Wi-FiOnly farther away",
      "25 or more",
      // Too few people and nobody look the same.
      "Not enough data",
      "Rising",
      "High",
      "71",
    ],
  ]);
  expect(screen.getByText(/It does not predict sales/)).toBeDefined();
});

test("filters are sent, kept in the address and can be cleared", async () => {
  const asked = serve({
    [LIST]: PAGE,
    [`${LIST}?category=coffee`]: NOTHING,
    [`${LIST}?category=coffee&time_window=any`]: { ...NOTHING, total: 1 },
  });
  open("/1/opportunities?category=coffee&cursor=x");

  await screen.findByText(/Nothing fits these filters/);
  const time = screen.getByRole("combobox", { name: "Time" });
  await userEvent.selectOptions(time, "No time named");
  await screen.findByText("1 need");
  // The filter stays in place, so a keyboard keeps its position.
  expect(document.activeElement).toBe(time);

  await userEvent.selectOptions(time, "All times");
  await userEvent.selectOptions(
    screen.getByRole("combobox", { name: "Category" }),
    "All categories",
  );
  await screen.findByText("2 needs");
  expect(asked.slice(1)).toEqual([
    `${LIST}?category=coffee`,
    `${LIST}?category=coffee&time_window=any`,
    `${LIST}?category=coffee`,
    LIST,
  ]);
});

test("more needs are added below", async () => {
  const first = PAGE.opportunities.slice(0, 1);
  const second = PAGE.opportunities.slice(1);
  serve({
    [LIST]: { ...PAGE, opportunities: first, next_cursor: "abc" },
    [`${LIST}?cursor=abc`]: { ...PAGE, opportunities: second },
  });
  open("/1/opportunities");

  await userEvent.click(
    await screen.findByRole("button", { name: "Show more needs" }),
  );
  await screen.findByText("Food and meals", { selector: "th" });
  expect(readRows()).toHaveLength(5);
  expect(screen.queryByRole("button", { name: "Show more needs" })).toBeNull();
});

test("a list that changed is loaded from the start", async () => {
  serve({
    [LIST]: { ...PAGE, next_cursor: "abc" },
    [`${LIST}?cursor=abc`]: 409,
  });
  open("/1/opportunities");

  await userEvent.click(
    await screen.findByRole("button", { name: "Show more needs" }),
  );
  const problem = await screen.findByRole("alert");
  within(problem).getByRole("heading", { name: "The list has changed" });
  await userEvent.click(
    within(problem).getByRole("button", { name: "Load it again" }),
  );
  await screen.findByRole("button", { name: "Show more needs" });
  expect(screen.queryByRole("alert")).toBeNull();
});

test("too little data is not an empty list", async () => {
  serve({
    [LIST]: { ...NOTHING, status: "not_enough_data", last_day: null },
  });
  open("/1/opportunities");

  await screen.findByText(/There is not enough data yet.*at least 5 people/);
  expect(screen.queryByRole("table")).toBeNull();
});

test("nothing missing is said", async () => {
  serve({ [LIST]: NOTHING });
  open("/1/opportunities");

  await screen.findByText(/Nothing is known to be missing/);
});

test("old data is named", async () => {
  serve({ [LIST]: { ...PAGE, is_old: true } });
  open("/1/opportunities");

  await screen.findByText("This is not up to date.");
});

test("an unknown filter in the address can be left", async () => {
  serve({ [LIST]: PAGE, [`${LIST}?category=x`]: 400 });
  open("/1/opportunities?category=x");

  await userEvent.click(
    await screen.findByRole("link", { name: "Show all needs" }),
  );
  await screen.findByText("2 needs");
});

test("the page has no known accessibility problems", async () => {
  serve({ [LIST]: PAGE });
  const { container } = open("/1/opportunities");
  await screen.findByText("2 needs");

  const { violations } = await axe.run(container, {
    // Colors need a real browser.
    rules: { "color-contrast": { enabled: false } },
  });
  expect(violations).toEqual([]);
});
