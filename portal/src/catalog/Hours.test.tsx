import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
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

function day(name: string) {
  return within(screen.getByRole("group", { name }));
}

function follow(name: string) {
  return userEvent.click(screen.getByRole("link", { name }));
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

test("saving without a change sends the same hours and version", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: withHours({}), [PUT]: 200 }, changes);
  await openHours();
  await follow("Edit hours");
  await press("Save hours");

  await screen.findByText("The opening hours were saved.");
  expect(document.activeElement).toBe(screen.getByRole("main"));
  const { week, days, version } = PLACE.hours;
  expect(changes.map(({ body }) => body)).toEqual([{ week, days, version }]);
});

test("days are set, copied, closed and forgotten", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: withHours({ days: [] }), [PUT]: 200 }, changes);
  await openHours();
  await follow("Edit hours");

  const until = day("Monday").getByLabelText("Until");
  await userEvent.clear(until);
  await userEvent.type(until, "23:30");
  await press("Use Monday for every day");
  await userEvent.selectOptions(day("Saturday").getByRole("combobox"), "Closed");
  await userEvent.selectOptions(
    day("Sunday").getByRole("combobox"),
    "Not known",
  );
  await press("Friday: add another time");
  await userEvent.type(
    day("Friday").getAllByLabelText("From")[1] as HTMLElement,
    "23:45",
  );
  await userEvent.type(
    day("Friday").getAllByLabelText("Until")[1] as HTMLElement,
    "01:00",
  );
  await press("Add a special day");
  await userEvent.type(screen.getByLabelText("Date"), "2026-12-31");
  await press("Save hours");

  await screen.findByText("The opening hours were saved.");
  const usual = { opens: "11:00", closes: "23:30" };
  expect(changes[0]?.body).toEqual({
    version: 1,
    week: [
      [usual],
      [usual],
      [usual],
      [usual],
      [usual, { opens: "23:45", closes: "01:00" }],
      [],
      null,
    ],
    days: [{ day: "2026-12-31", hours: [] }],
  });
});

test("an empty time is not sent", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: withHours({}), [PUT]: 200 }, changes);
  await openHours();
  await follow("Edit hours");
  await userEvent.selectOptions(day("Thursday").getByRole("combobox"), "Open");
  await press("Save hours");

  expect(changes).toEqual([]);
});

test("the reason of a refusal is shown, and what was typed stays", async () => {
  const reason = "Two opening times of a day overlap.";
  serve({ [PATH]: withHours({}), [PUT]: { status: 400, reason } });
  await openHours();
  await follow("Edit hours");
  await press("Remove special day 1");
  await press("Save hours");

  await screen.findByText(new RegExp(reason));
  expect(screen.queryByLabelText("Date")).toBeNull();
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
  await follow("Add hours");
  expect(screen.getByRole("form", { name: "Edit opening hours" })).toBeDefined();
});

test("the form is accessible", async () => {
  serve({ [PATH]: withHours({}) });
  await openHours();
  await follow("Edit hours");

  const result = await axe.run(document.body, {
    // jsdom draws nothing, so colors can't be measured.
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(result.violations.map(({ id }) => id)).toEqual([]);
});
