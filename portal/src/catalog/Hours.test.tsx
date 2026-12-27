import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import type { CatalogHours, CatalogLocation, CatalogPage } from "../api";
import { CATALOG, open, serve } from "../testing/server";

const PATH = "/businesses/1/catalog";
const PUT = `PUT ${PATH}/locations/5/hours`;
const PLACE = CATALOG.locations[0] as CatalogLocation;

function withHours(change: Partial<CatalogHours>): CatalogPage {
  const hours = { ...PLACE.hours, ...change };

  return { ...CATALOG, locations: [{ ...PLACE, offers: [], hours }] };
}

function press(name: string) {
  return userEvent.click(screen.getByRole("button", { name }));
}

function fact(term: string) {
  return screen.getByText(term).nextElementSibling?.textContent;
}

async function openHours() {
  open("/1/catalog");
  await screen.findByRole("heading", { name: "Opening hours" });
}

test("the hours say when it is open, closed or not known", async () => {
  serve({ [PATH]: withHours({}) });
  await openHours();

  expect(fact("Monday")).toBe("11 AM to 10 PM");
  expect(fact("Tuesday")).toBe("11 AM to 2 PM, 6 PM to 2 AM the next day");
  expect(fact("Wednesday")).toBe("Closed");
  expect(fact("Thursday")).toBe("Not known");
  expect(fact("January 1, 2027")).toBe("Closed");
});

test("old hours are confirmed as they are", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  let isKnown = false;
  serve(
    {
      [PATH]: () => withHours({ is_known: isKnown, version: isKnown ? 2 : 1 }),
      [PUT]: () => {
        isKnown = true;
        return 200;
      },
    },
    changes,
  );
  await openHours();
  await press("Yes, these hours are right");

  await waitFor(() => {
    expect(screen.queryByText("This is too old to count.")).toBeNull();
  });
  expect(changes[0]?.body).toMatchObject({ week: PLACE.hours.week, version: 1 });
});

test("a place without hours asks for them", async () => {
  const week = PLACE.hours.week.map(() => null);
  serve({
    [PATH]: withHours({ week, days: [], confirmed_at: null, is_known: false }),
  });
  await openHours();

  expect(screen.queryByText("This is too old to count.")).toBeNull();
  screen.getByRole("link", { name: "Add hours" });
});
