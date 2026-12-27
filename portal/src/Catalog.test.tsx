import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import type { CatalogLocation, CatalogOffer } from "./api";
import { CATALOG, open, serve } from "./testing/server";

const PATH = "/businesses/1/catalog";
const PLACE = CATALOG.locations[0] as CatalogLocation;
const [MEAL, COFFEE] = PLACE.offers as [
  CatalogOffer,
  CatalogOffer,
];

function withOffers(...offers: CatalogOffer[]) {
  return { ...CATALOG, locations: [{ ...PLACE, offers }] };
}

async function openCatalog() {
  open("/1/catalog/items/7");
  await screen.findByRole("heading", { name: "What Invented Noodle Bar offers" });
}

function press(name: string, inside: HTMLElement = document.body) {
  return userEvent.click(within(inside).getByRole("button", { name }));
}

function choose(name: string, option: string) {
  return userEvent.selectOptions(screen.getByRole("combobox", { name }), option);
}

function fact(offer: string, term: string) {
  const article = screen.getByRole("article", { name: offer });

  return within(article).getByText(term).nextElementSibling?.textContent;
}

test("each offer says what is known", async () => {
  serve({ [PATH]: CATALOG });
  await openCatalog();

  expect(fact("Food and meals", "Price")).toBe("From $14.50");
  expect(fact("Food and meals", "On offer")).toBe("Yes");
  expect(fact("Food and meals", "Has")).toBe("Vegetarian options");
  expect(fact("Food and meals", "Does not have")).toBe("Delivery");
  expect(fact("Food and meals", "Confirmed")).toBe("December 14, 2026");
  expect(fact("Coffee and tea", "Price")).toBe("Not known");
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

  const status = await screen.findByText("Confirmed: Coffee and tea.");
  expect(document.activeElement).toBe(status);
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
  expect(screen.getByText(/Nothing is known about what you offer/)).toBeDefined();

  await press("Add an offer");
  await choose("What is it?", "Food and meals");
  await userEvent.type(screen.getByRole("textbox"), "9.5");
  await choose("Wi-Fi", "Yes");
  await choose("Delivery", "No");
  await press("Save");

  // What was typed is still there after an error.
  await screen.findByText(/Check your connection/);
  expect(screen.getByRole<HTMLInputElement>("textbox").value).toBe("9.5");

  isDown = false;
  await press("Save");
  await screen.findByText("The offer was added.");
  expect(screen.queryByRole("form")).toBeNull();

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
  await press("Change", screen.getByRole("article", { name: "Food and meals" }));
  await press("Save");

  await screen.findByText("Saved.");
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
  await press("Change", screen.getByRole("article", { name: "Food and meals" }));
  const price = screen.getByRole("textbox");
  await userEvent.clear(price);
  await userEvent.type(price, "about 10");
  await press("Save");

  expect(screen.getByText(/Write a price such as/)).toBeDefined();
  expect(price.getAttribute("aria-invalid")).toBe("true");
  expect(document.activeElement).toBe(price);
  expect(changes).toEqual([]);
});

test("somebody else was faster", async () => {
  const reason = "Somebody changed this in the meantime. Load it again.";
  let price = 1450;
  serve({
    [PATH]: () => withOffers({ ...MEAL, price_cents: price }),
    [`PUT ${PATH}/offers/7`]: { status: 409, reason },
  });
  await openCatalog();
  await press("Change");
  await press("Save");
  await screen.findByText(new RegExp(reason));

  price = 1600;
  await press("Load it again");
  await waitFor(() => {
    expect(fact("Food and meals", "Price")).toBe("From $16");
  });
});

test("removing asks first", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: withOffers(MEAL), [`DELETE ${PATH}/offers/7?version=3`]: 204 }, changes);
  await openCatalog();

  await press("Remove");
  expect(document.activeElement?.textContent).toBe("Keep it");
  await press("Keep it");
  expect(changes).toEqual([]);

  await press("Remove");
  await press("Remove it");
  await screen.findByText("Removed: Food and meals.");
  expect(changes).toHaveLength(1);
});

test("somebody who lost the role is told", async () => {
  serve({ [PATH]: withOffers(MEAL), [`PUT ${PATH}/offers/7`]: 404 });
  await openCatalog();
  await press("Change");
  await press("Save");

  await screen.findByText(/you may no longer change it/);
});

test("a business without an address", async () => {
  serve({ [PATH]: { ...CATALOG, locations: [] } });
  await openCatalog();

  expect(screen.getByText(/has no address yet/)).toBeDefined();
  const main = within(screen.getByRole("main"));
  expect(main.queryByRole("button")).toBeNull();
});

test("the page and its form are accessible", async () => {
  serve({ [PATH]: CATALOG });
  await openCatalog();
  await press("Add an offer");

  const result = await axe.run(document.body, {
    // jsdom draws nothing, so colors can't be measured.
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(result.violations.map(({ id }) => id)).toEqual([]);
});
