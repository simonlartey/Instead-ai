import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import type { OwnOffer, OffersPage } from "./api";
import { EVIDENCE, OFFERS, open, serve } from "./testing/server";

const PATH = "/businesses/1/offers";
const NEED = EVIDENCE.opportunity.id;
const EVIDENCE_PATH = `/businesses/1/opportunities/${NEED}`;
const [DRAFT, RUNNING] = OFFERS.offers as [OwnOffer, OwnOffer];

function withOffers(...offers: OwnOffer[]): OffersPage {
  return { ...OFFERS, offers };
}

function press(name: string) {
  return userEvent.click(screen.getByRole("button", { name }));
}

async function openForm() {
  open("/1/offers/1");
  await userEvent.click(await screen.findByRole("link", { name: "Change" }));
  await screen.findByLabelText("Title");
}

test("an opportunity leads to a filled-in draft", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  let isDown = true;
  serve(
    {
      [EVIDENCE_PATH]: EVIDENCE,
      [PATH]: OFFERS,
      [`POST ${PATH}`]: () => (isDown ? 502 : 201),
    },
    changes,
  );
  open(`/1/opportunities/${NEED}`);
  await userEvent.click(
    await screen.findByRole("link", { name: "Write an offer" }),
  );

  const title = await screen.findByLabelText<HTMLInputElement>("Title");
  expect(title.value).toBe("Food and meals, up to $10");
  await userEvent.type(
    screen.getByLabelText("What do people get?"),
    "Soup and tea.",
  );
  const preview = within(
    screen.getByRole("region", { name: "What people will see" }),
  );
  expect(preview.getByText("Soup and tea.")).toBeDefined();
  expect(preview.getByText(/\$10 · 20 places · 14 days/)).toBeDefined();

  await press("Save the draft");
  await screen.findByText(/Check your connection/);
  isDown = false;
  await press("Save the draft");
  await screen.findByText("The draft was saved.");

  const [first, second] = changes.map(({ body }) => body);
  expect(first).toEqual({
    opportunity_id: NEED,
    request_id: expect.stringMatching(/^[0-9a-f-]{36}$/) as string,
    location_id: 5,
    title: "Food and meals, up to $10",
    details: "Soup and tea.",
    price_cents: 1000,
    capacity: 20,
    interest_goal: null,
    runs_days: 14,
  });
  expect(second).toEqual(first);
});

test("a draft is changed with the version that was seen", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: withOffers(DRAFT), [`PUT ${PATH}/1`]: 200 }, changes);
  await openForm();
  await userEvent.type(screen.getByLabelText(/must want it first/), "8");
  await press("Save the draft");

  await screen.findByText("The draft was saved.");
  expect(changes[0]?.body).toMatchObject({
    version: 1,
    title: "Late $10 menu",
    interest_goal: 8,
  });
});

test("a goal below the smallest group is not sent", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: withOffers(DRAFT) }, changes);
  await openForm();
  await userEvent.type(screen.getByLabelText(/must want it first/), "4");
  await press("Save the draft");

  expect(changes).toEqual([]);
});

test("only a draft can be changed", async () => {
  serve({ [PATH]: withOffers(RUNNING) });
  open("/1/offers/2/edit");

  await screen.findByRole("heading", { name: "You can’t open this page" });
});

test("the form is accessible", async () => {
  serve({ [PATH]: OFFERS });
  await openForm();

  const result = await axe.run(document.body, {
    // jsdom draws nothing, so colors can't be measured.
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(result.violations.map(({ id }) => id)).toEqual([]);
});
