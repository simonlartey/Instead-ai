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

function follow(name: string) {
  return userEvent.click(screen.getByRole("link", { name }));
}

function choose(name: string, option: string) {
  return userEvent.selectOptions(screen.getByRole("combobox", { name }), option);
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

test("a new offer is sent, and again with the same ID", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  let isDown = true;
  serve(
    {
      [PATH]: withOffers(),
      [`POST ${PATH}/offers`]: () => (isDown ? 502 : 201),
    },
    changes,
  );
  await openCatalog();
  expect(screen.getByText(/Nothing is known about what you sell/)).toBeDefined();

  await follow("Add an item");
  await choose("What is it?", "Food and meals");
  await userEvent.type(screen.getByRole("textbox"), "9.5");
  await choose("Wi-Fi", "Yes");
  await choose("Delivery", "No");
  await press("Add this item");

  // What was typed is still there after an error.
  await screen.findByText(/Check your connection/);
  expect(screen.getByRole<HTMLInputElement>("textbox").value).toBe("9.5");

  isDown = false;
  await press("Add this item");
  await findNotice("The item was added.");
  await waitFor(() => {
    expect(screen.queryByRole("form", { name: "Add an item" })).toBeNull();
  });

  const [first, second] = changes.map(({ body }) => body);
  expect(first).toEqual({
    location_id: 5,
    request_id: expect.stringMatching(/^[0-9a-f-]{36}$/) as string,
    category: "meals",
    price_cents: 950,
    needs_met: ["wifi"],
    needs_not_met: ["delivery"],
    availability: "available",
  });
  expect(second).toEqual(first);
});

test("the form starts with what is saved, and sends its version", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: CATALOG, [`PUT ${PATH}/offers/7`]: 200 }, changes);
  await openCatalog();
  await follow("Edit Food and meals");
  await press("Save and confirm");

  await screen.findByText("Saved and confirmed.");
  expect(changes[0]?.body).toEqual({
    version: 3,
    category: "meals",
    price_cents: 1450,
    needs_met: ["vegetarian"],
    needs_not_met: ["delivery"],
    availability: "available",
  });
});

test("a price that can't be read is not sent", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: CATALOG }, changes);
  await openCatalog();
  await follow("Edit Food and meals");
  const price = screen.getByRole("textbox");
  await userEvent.clear(price);
  await userEvent.type(price, "about 10");
  await press("Save and confirm");

  expect(screen.getByText(/Write a price such as/)).toBeDefined();
  expect(price.getAttribute("aria-invalid")).toBe("true");
  expect(document.activeElement).toBe(price);
  expect(changes).toEqual([]);
});

test("the price says what it means for the largest need", async () => {
  serve({ [LIST]: NEEDS });
  open("/1/catalog/items/7");
  const price = await screen.findByLabelText("Lowest price");
  screen.getByText("People who look for this late at night pay up to $10.");

  await userEvent.clear(price);
  await userEvent.type(price, "9");
  screen.getByText(/^This fits/);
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

test("a form that is gone can’t be opened", async () => {
  serve({});
  open("/1/catalog/items/99");

  await screen.findByRole("heading", { name: "You can’t open this page" });
});

test("somebody else was faster", async () => {
  const reason = "Somebody changed this in the meantime. Load it again.";
  let price = 1450;
  serve({
    [PATH]: () =>
      withOffers({ ...MEAL, price_cents: price, version: price }),
    [`PUT ${PATH}/offers/7`]: { status: 409, reason },
  });
  await openCatalog();
  await follow("Edit Food and meals");
  await press("Save and confirm");
  await screen.findByText(new RegExp(reason));

  price = 1600;
  await press("Load it again");
  await waitFor(() => {
    expect(screen.getByRole<HTMLInputElement>("textbox").value).toBe("16");
  });
});

test("removing asks first", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: withOffers(MEAL), [`DELETE ${PATH}/offers/7?version=3`]: 204 }, changes);
  await openCatalog();

  await follow("Edit Food and meals");
  await press("Remove this item");
  expect(document.activeElement?.textContent).toBe("Keep it");
  await press("Keep it");
  expect(changes).toEqual([]);

  await press("Remove this item");
  await press("Remove it");
  await screen.findByText("The item was removed.");
  expect(changes).toHaveLength(1);
});

test("somebody who lost the role is told", async () => {
  serve({ [PATH]: withOffers(MEAL), [`PUT ${PATH}/offers/7`]: 404 });
  await openCatalog();
  await follow("Edit Food and meals");
  await press("Save and confirm");

  await screen.findByText(/you may no longer change it/);
});

test("a business without an address", async () => {
  serve({ [PATH]: { ...CATALOG, locations: [] } });
  open("/1/catalog");

  await screen.findByText(/has no address yet/);
  const main = within(screen.getByRole("main"));
  expect(main.queryByRole("button")).toBeNull();
});

test("the page and its form are accessible", async () => {
  serve({ [PATH]: CATALOG });
  await openCatalog();
  await follow("Add an item");

  const result = await axe.run(document.body, {
    // jsdom draws nothing, so colors can't be measured.
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(result.violations.map(({ id }) => id)).toEqual([]);
});
