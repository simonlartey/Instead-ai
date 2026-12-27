import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import type { CatalogLocation, CatalogOffer } from "../api";
import { CATALOG, EVIDENCE, LIST, open, PAGE, serve } from "../testing/server";

const PATH = "/businesses/1/catalog";
const PLACE = CATALOG.locations[0] as CatalogLocation;
const [MEAL, COFFEE] = PLACE.offers as [
  CatalogOffer,
  CatalogOffer,
];

const NEEDS = { ...PAGE, opportunities: [EVIDENCE.opportunity] };

function withOffers(...offers: CatalogOffer[]) {
  return { ...CATALOG, locations: [{ ...PLACE, offers }] };
}

async function openCatalog() {
  open("/1/catalog");
  await screen.findByRole("heading", { name: "What you sell" });
}

function press(name: string) {
  return userEvent.click(screen.getByRole("button", { name }));
}

function item(name: string) {
  return within(screen.getByRole("article", { name }));
}

/** The last word on it is in the message, as the button is gone. */
async function findNotice(text: string) {
  await screen.findByText(text);
  expect(document.activeElement).toBe(screen.getByRole("main"));
}

test("each offer says what is known", async () => {
  serve({ [PATH]: CATALOG });
  await openCatalog();

  const answer = (term: string) =>
    item("Food and meals").getByText(term).nextElementSibling?.textContent;
  item("Food and meals").getByText("From $14.50");
  item("Food and meals").getByText(/confirmed December 14, 2026/);
  expect(answer("You have")).toBe("Vegetarian options");
  expect(answer("You don’t have")).toBe("Delivery");
  expect(answer("Not answered")).toBe("Wi-Fi");
  item("Coffee and tea").getByText(/No price yet.*it now: not known/);
  // Only the old one asks.
  expect(screen.getAllByText("This is too old to count.")).toHaveLength(1);
});

test("an old offer is confirmed with the same facts", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  let isConfirmed = false;
  serve(
    {
      [PATH]: () =>
        isConfirmed
          ? withOffers(MEAL, { ...COFFEE, version: 2, is_known: true })
          : CATALOG,
      [`PUT ${PATH}/offers/8`]: () => {
        isConfirmed = true;
        return 200;
      },
    },
    changes,
  );
  await openCatalog();
  await press("Yes, still right");

  await findNotice("Confirmed: Coffee and tea.");
  await waitFor(() => {
    expect(screen.queryByText("This is too old to count.")).toBeNull();
  });
  expect(changes).toHaveLength(1);
  expect(changes[0]?.body).toMatchObject({
    version: 1,
    category: "coffee",
    price_cents: null,
    availability: "unknown",
  });
});

test("the catalog is beside what people miss most of it", async () => {
  serve({ [LIST]: NEEDS });
  await openCatalog();

  screen.getByRole("heading", { name: "Food and meals, late at night" });
  screen.getByText("$4.50 too high");
  screen.getByRole("link", { name: "See the evidence" });
});

test("nothing that the business sells is missing", async () => {
  serve({ [LIST]: { ...PAGE, opportunities: [] } });
  await openCatalog();

  screen.getByText(/Nothing that you sell is missing/);
});

test("a business without an address", async () => {
  serve({ [PATH]: { ...CATALOG, locations: [] } });
  open("/1/catalog");

  await screen.findByText(/has no address yet/);
  const main = within(screen.getByRole("main"));
  expect(main.queryByRole("button")).toBeNull();
});

test("the page is accessible", async () => {
  serve({ [PATH]: CATALOG });
  await openCatalog();

  const result = await axe.run(document.body, {
    // jsdom draws nothing, so colors can't be measured.
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(result.violations.map(({ id }) => id)).toEqual([]);
});
