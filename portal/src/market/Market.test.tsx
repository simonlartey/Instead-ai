import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import type { CatalogPage, Need, OpportunityPage } from "../api";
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
  serve,
} from "../testing/server";

const ONE = "/businesses/1/opportunities/";
const [FOOD, CARE, STUDY] = ["food", "care", "study"] as const;

function need(changes: Partial<Need>): Need {
  return { ...EVIDENCE.opportunity.need, ...changes };
}

function item(id: string, asked: Partial<Need>, not_found: number | null) {
  const { opportunity } = EVIDENCE;

  return {
    ...opportunity,
    id,
    need: need(asked),
    people_at_least: { ...opportunity.people_at_least, not_found },
  };
}

// Four needs, of which two are the same on other days.
const NEEDS: OpportunityPage = {
  ...PAGE,
  total: 4,
  opportunities: [
    {
      ...item(
        CARE,
        {
          category: "personal_care",
          category_label: "Personal care",
          time_window: null,
          time_window_label: null,
        },
        30,
      ),
      score: 99,
    },
    item(FOOD, {}, 60),
    item(`${FOOD}-2`, { week_part: "weekend" }, null),
    {
      ...item(
        STUDY,
        {
          category: "study_place",
          category_label: "Place to study or work",
          time_window: "evening",
          time_window_label: "Evening (5 to 10 PM)",
          max_price_cents: null,
          price_label: null,
        },
        50,
      ),
      sureness: "high",
      kind: "partly_covered",
      cover: "far_away",
    },
  ],
};

function openMarket(path = "", answers = {}) {
  const asked = serve({
    [LIST]: NEEDS,
    [`${ONE}${FOOD}`]: EVIDENCE,
    [`${ONE}${CARE}`]: EVIDENCE,
    [`${ONE}${STUDY}`]: EVIDENCE,
    [`${ONE}${FOOD}-2`]: EVIDENCE,
    ...answers,
  });

  return { asked, ...open(`/1/opportunities${path}`) };
}

async function findRows() {
  const list = await screen.findByRole("region", { name: "Unmet needs" });

  return within(list)
    .getAllByRole("listitem")
    .map((row) => row.textContent);
}

/** The column beside the list. */
async function findDetails() {
  return within(
    await screen.findByRole("complementary", { name: "Details" }),
  );
}

test("each need is one row with its weekdays and weekends", async () => {
  openMarket();

  expect(await findRows()).toEqual([
    "Food and meals Late night, up to $10 Low certainty" +
      "60+, 60+ found nothing on weekdays" +
      "<5, Under 5 found nothing on weekends",
    "Place to study or work Evening Only farther away High certainty" +
      "50+, 50+ found nothing on weekdays" +
      "–, nothing to show on weekends",
    "Personal care Any time, up to $10 Low certainty" +
      "30+, 30+ found nothing on weekdays" +
      "–, nothing to show on weekends",
  ]);
  screen.getByText("3 unmet needs");
  screen.getByText(/invented data\)\. Counted until December 23, 2026/);
});

test("a time in the map filters the needs, and can be left again", async () => {
  openMarket();
  const evening = await screen.findByRole("button", {
    name: /^Weekdays, Evening:.*50\+.*Place to study/,
  });

  await userEvent.click(evening);
  expect(await findRows()).toHaveLength(1);
  expect(evening.getAttribute("aria-pressed")).toBe("true");

  // Together with the other choice nothing is left.
  await userEvent.click(screen.getByRole("button", { name: "What you sell" }));
  await screen.findByRole("heading", { name: "No unmet need here" });
  await userEvent.click(screen.getByRole("button", { name: "Show all needs" }));
  expect(await findRows()).toHaveLength(3);
});

test("the choices stay in the address of a need", async () => {
  openMarket("?sort=score");

  expect((await findRows())[0]).toMatch(/^Personal care/);
  await userEvent.selectOptions(
    screen.getByRole("combobox", { name: "Sort by" }),
    "Certainty",
  );
  expect((await findRows())[0]).toMatch(/^Place to study/);
  expect(
    screen
      .getByRole("link", { name: /^Place to study/ })
      .getAttribute("href"),
  ).toBe("/1/opportunities/study?sort=certainty");
});

test("the first need is beside the list, and another can be opened", async () => {
  const { asked } = openMarket();

  const details = await findDetails();
  await details.findByRole("heading", { name: "Food and meals, late at night" });
  await userEvent.click(screen.getByRole("link", { name: /^Personal care/ }));
  await details.findByRole("heading", { name: "Personal care" });
  details.getByText(/You don’t list personal care/);
  expect(asked.filter((path) => path.startsWith(ONE))).toEqual([
    `${ONE}${FOOD}`,
    `${ONE}${CARE}`,
  ]);
  // Only the evidence of a need is loaded for it.
  expect(asked.filter((path) => path === LIST)).toHaveLength(1);
});

test("the own business is compared with the need", async () => {
  const offers = OFFERS.offers.map((offer) => ({
    ...offer,
    opportunity_id: FOOD,
  }));
  openMarket(`/${FOOD}`, {
    "/businesses/1/offers": { ...OFFERS, offers },
  });

  const details = await findDetails();
  await details.findByText("$4.50 too high");
  details.getByText("Open for part of it");
  details.getByRole("link", { name: "Late $10 menu" });
  expect(
    details
      .getByRole("link", { name: "Write an offer" })
      .getAttribute("href"),
  ).toBe(`/1/offers/new/${FOOD}`);
});

test("what is not known about the own business is said", async () => {
  const [location] = CATALOG.locations;
  const [food] = location?.offers ?? [];
  const catalog = {
    ...CATALOG,
    locations: [
      {
        ...location,
        hours: { ...location?.hours, is_known: false },
        offers: [{ ...food, price_cents: null, is_known: false }],
      },
    ],
  } as CatalogPage;
  const asked = need({ needs: ["wifi", "vegetarian"], need_labels: ["Wi-Fi", "Vegetarian options"] });
  openMarket("", {
    "/businesses/1/catalog": catalog,
    [LIST]: { ...NEEDS, opportunities: [item(FOOD, asked, 60)] },
  });

  const details = await findDetails();
  await details.findByText("Your catalog has no price for it.", { exact: false });
  details.getByText(/Your hours are missing or too old to count/);
  details.getByText("Not answered");
  details.getByText("You have it");
  details.getByRole("link", { name: "Confirm it" });
});

test("the evidence names shops, doubts, trend and score", async () => {
  openMarket(`/${FOOD}`);

  const details = await findDetails();
  const shop = await details.findByText("Invented Noodle Bar (you)");
  expect(shop.closest("li")?.textContent).toBe(
    "Invented Noodle Bar (you)Does not fitClosed at this time. Costs more " +
      "than $10. 0.2 miles. Confirmed December 15, 2026.",
  );
  details.getByText("Fewer than three offers have clear answers.");
  details.getByText("Too early to say");
  details.getByText("Food and meals: ramen, late");
  details.getByText(/It is not a forecast of sales/);
  details.getByText(/54% of the score/);
  details.getByText(/Left out/);

  // The arrow keys read the chart, from the newest week back.
  const chart = details.getByRole("img", { name: /December|Dec 14: 575\+/ });
  chart.focus();
  await userEvent.keyboard("{ArrowRight}{ArrowLeft}");
  expect(details.getByText("Week from Dec 7")).toBeDefined();
  await userEvent.keyboard("{Escape}");
  expect(details.queryByText("Week from Dec 7")).toBeNull();
});

test("evidence without shops, weeks or doubts leaves them out", async () => {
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
  openMarket(`/${FOOD}`, { [`${ONE}${FOOD}`]: { ...EVIDENCE, opportunity } });

  const details = await findDetails();
  await details.findByText("We found no reason to doubt it.");
  details.getByText(/^We don’t know of any offer here/);
  expect(details.queryByRole("img")).toBeNull();
  expect(details.queryByText(/own words/)).toBeNull();
});

test("a phone shows the list first, then the need in its place", async () => {
  showOn("phone");
  const { asked } = openMarket();

  await userEvent.click(
    await screen.findByRole("link", { name: /^Food and meals/ }),
  );
  await screen.findByRole("heading", { name: "Evidence" });
  expect(document.activeElement).toBe(screen.getByRole("main"));
  expect(screen.queryByText("3 unmet needs")).toBeNull();
  await userEvent.click(screen.getByRole("link", { name: "Needs" }));
  await screen.findByText("3 unmet needs");
  expect(asked.filter((path) => path.startsWith(ONE))).toHaveLength(1);
});

test("more than one page of needs is loaded", async () => {
  const [first, ...others] = NEEDS.opportunities;
  openMarket("", {
    [LIST]: { ...NEEDS, opportunities: [first], next_cursor: "a=" },
    [`${LIST}&cursor=a%3D`]: { ...NEEDS, opportunities: others },
  });

  expect(await findRows()).toHaveLength(3);
});

test("a need that is gone is said, and the list stays", async () => {
  openMarket("/gone");

  const details = await findDetails();
  await details.findByText("This need is not on the list any more");
  expect(await findRows()).toHaveLength(3);
});

test("too little data and nothing missing are not the same", async () => {
  const nothing = { ...PAGE, total: 0, opportunities: [] };
  const { unmount } = openMarket("", {
    [LIST]: { ...nothing, status: "not_enough_data", last_day: null },
  });
  await screen.findByText(/at least 5 people ask for the same thing/);
  unmount();

  openMarket("", { [LIST]: { ...nothing, is_old: true } });
  await screen.findByRole("heading", { name: "Nothing is known to be missing" });
  screen.getByText("This is not up to date.");
  expect(screen.queryByRole("complementary", { name: "Details" })).toBeNull();
});

test("a role without the offers and the catalog sees the market", async () => {
  const { asked } = openMarket("", {
    "/me/businesses": me([
      { ...NOODLE_BAR, permissions: ["see_opportunities"] },
    ]),
  });

  const details = await findDetails();
  await details.findByText("How sure we are");
  expect(screen.queryByText("Your business beside this need")).toBeNull();
  expect(screen.queryByRole("link", { name: "Write an offer" })).toBeNull();
  expect(asked.filter((path) => /catalog|offers/.test(path))).toEqual([]);
});

test.each(["laptop", "phone"] as const)(
  "the page has no known accessibility problems on a %s",
  async (device) => {
    showOn(device);
    const { container } = openMarket();
    await findRows();

    const { violations } = await axe.run(container, {
      // Colors need a real browser.
      rules: { "color-contrast": { enabled: false } },
    });
    expect(violations).toEqual([]);
  },
);
