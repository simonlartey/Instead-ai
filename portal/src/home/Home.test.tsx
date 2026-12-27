import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test, vi } from "vitest";

import type { CatalogPage, Need, OffersPage, Opportunity, Span } from "../api";
import { showOn } from "../testing/screen";
import {
  CATALOG,
  EVIDENCE,
  LIST,
  me,
  NOODLE_BAR,
  OFFERS,
  open,
  PAGE,
  RESULTS,
  serve,
} from "../testing/server";
import { describeMain, findMainNeed } from "./headline";
import { listTasks } from "./tasks";

const RESULTS_PATH = "/businesses/1/offers/2/results";
const [DRAFT, RUNNING] = OFFERS.offers as [
  OffersPage["offers"][number],
  OffersPage["offers"][number],
];

function region(name: RegExp | string) {
  const pane = screen.getByRole("heading", { name }).closest("section");

  return within(pane ?? document.body);
}

test("the home page is the first one, and shows four parts", async () => {
  vi.useFakeTimers({ now: new Date("2027-01-25"), toFake: ["Date"] });
  serve({ [RESULTS_PATH]: RESULTS });
  open("/");

  await screen.findByRole("heading", { name: "Needs you" });
  region(/^People look for food/).getByRole("link", { name: "Open the market" });
  expect(
    region("Needs you")
      .getAllByRole("heading", { level: 3 })
      .map((task) => task.textContent),
  ).toEqual([
    "Finish “Late $10 menu”",
    "Confirm coffee and tea",
    "Answer a question in your catalog",
  ]);
  const offers = region("Your offers");
  expect(offers.getByText(/places claimed/).textContent).toBe(
    "9 of 40 places claimed",
  );
  expect(offers.getByText(/came and used it/).textContent).toBe(
    "6 of 9 came and used it",
  );
  expect((await offers.findByText(/^After Noodle night/)).textContent).toMatch(
    /went from 15\+ to 5\+\. Other things can cause this too/,
  );
  vi.useRealTimers();
});

test("choosing a category changes the chart", async () => {
  serve({});
  open("/1/home");

  await userEvent.click(
    await screen.findByRole("button", { name: /^Coffee and tea/ }),
  );
  region("Local demand").getByText("Coffee and tea, last week");
  region("Local demand").getByRole("img", { name: /^Coffee and tea\. / });
});

test("without data and offers each part says what is next", async () => {
  serve({
    [LIST]: { ...PAGE, status: "not_enough_data", opportunities: [] },
    "/businesses/1/demand": { ...PAGE, mondays: [], categories: [] },
    "/businesses/1/offers": { ...OFFERS, offers: [] },
    "/businesses/1/catalog": { ...CATALOG, locations: [] },
  });
  open("/1/home");

  await screen.findByRole("heading", { name: "Not enough data yet" });
  screen.getByText(/after the first whole one/);
  screen.getByText(/None is published yet/);
  region("Needs you").getByRole("link", { name: "Add it: Say what you sell" });
});

test("a role with only the market sees no offers", async () => {
  const asked = serve({
    "/me/businesses": me([
      { ...NOODLE_BAR, permissions: ["see_opportunities"] },
    ]),
    [LIST]: { ...PAGE, opportunities: [] },
  });
  open("/1/home");

  await screen.findByRole("heading", { name: "Nothing is known to be missing" });
  screen.getByText("Nothing open");
  expect(screen.queryByRole("heading", { name: "Your offers" })).toBeNull();
  expect(asked.filter((path) => /offers|catalog/.test(path))).toEqual([]);
});

test("a phone starts with the tasks", async () => {
  showOn("phone");
  serve({});
  open("/1/home");

  await screen.findByRole("heading", { name: "Needs you" });
  expect(
    screen
      .getAllByRole("heading", { level: 2 })
      .map((heading) => heading.textContent)[0],
  ).toBe("Needs you");
});

function lateFood(changes: Partial<Need> = {}): Opportunity {
  const { opportunity } = EVIDENCE;

  return { ...opportunity, need: { ...opportunity.need, ...changes } };
}

function sell(hours: [string, string] | null, price: number | null) {
  const [location] = CATALOG.locations as [CatalogPage["locations"][number]];
  const spans: Span[] | null = hours && [
    { opens: hours[0], closes: hours[1] },
  ];

  return {
    ...CATALOG,
    locations: [
      {
        ...location,
        hours: { ...location.hours, week: Array(7).fill(spans) as Span[][] },
        offers: location.offers.map((offer) => ({
          ...offer,
          price_cents: price,
        })),
      },
    ],
  };
}

test.each([
  [["11:00", "22:00"], 1400, "food after you close at 10 PM"],
  [["11:00", "23:30"], 900, "food late at night, and you are open for part of it"],
  [["22:00", "06:00"], 1250, "food late at night, and your price is $2.50 too high"],
  [["22:00", "06:00"], 1000, "food late at night and don’t find it"],
  [null, null, "food late at night and don’t find it"],
] as const)("open %s for %s cents: %s", (hours, price, text) => {
  const own = sell(hours && [...hours], price);

  expect(describeMain(lateFood(), own)).toBe(`People look for ${text}`);
});

test("the first sentence is about what the business sells", () => {
  const early = lateFood({ time_window: "morning" });
  const other = {
    ...lateFood({ category: "repairs", category_label: "Repairs" }),
    people_at_least: { ...lateFood().people_at_least, not_found: 90 },
  };

  expect(describeMain(early, sell(["17:00", "22:00"], 900))).toBe(
    "People look for food before you open at 5 PM",
  );
  expect(findMainNeed([other, early], CATALOG)).toBe(early);
  expect(findMainNeed([other, early], null)).toBe(other);
  expect(describeMain(other, null)).toBe(
    "People look for repairs late at night and find nothing",
  );
});

test("tasks say why they matter", () => {
  const offers: OffersPage = {
    ...OFFERS,
    offers: [
      { ...DRAFT, review_note: "Name the drink." },
      { ...RUNNING, state: "ready" },
    ],
  };
  const [location] = CATALOG.locations;
  const catalog = {
    ...CATALOG,
    locations: [
      { ...location, hours: { ...location?.hours, is_known: false } },
    ],
  } as CatalogPage;

  expect(
    listTasks([], catalog, offers).map(({ about }) => about),
  ).toEqual([
    "Instead asked for a change: Name the drink.",
    "It can start now, with 40 places for 14 days.",
    "They are missing or too old, so they don’t count.",
    "You confirmed this more than 90 days ago, so it does not count.",
    "We don’t know about Wi-Fi, so it does not count.",
  ]);
});

test.each(["laptop", "phone"] as const)(
  "the page has no known accessibility problems on a %s",
  async (device) => {
    showOn(device);
    serve({});
    const { container } = open("/1/home");
    await screen.findByRole("heading", { name: "Needs you" });

    const { violations } = await axe.run(container, {
      // Colors need a real browser.
      rules: { "color-contrast": { enabled: false } },
    });
    expect(violations).toEqual([]);
  },
);
