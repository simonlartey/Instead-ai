import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import type { OwnOffer, OffersPage } from "../api";
import {
  EVIDENCE,
  LIST,
  OFFERS,
  open,
  PAGE,
  serve,
} from "../testing/server";

const PATH = "/businesses/1/offers";
const NEED = EVIDENCE.opportunity.id;
const EVIDENCE_PATH = `/businesses/1/opportunities/${NEED}`;
const NEEDS = {
  ...PAGE,
  opportunities: [EVIDENCE.opportunity, ...PAGE.opportunities.slice(1)],
};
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

/** The column beside the form. */
function preview() {
  return within(screen.getByRole("complementary", { name: "Details" }));
}

test("an opportunity leads to a filled-in draft", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  let isDown = true;
  serve(
    {
      [LIST]: NEEDS,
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
  preview().getByText("Soup and tea.");
  preview().getByText("$10", { selector: "b" });
  preview().getByText("20 places, 14 days");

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
  await userEvent.type(screen.getByLabelText("Interest needed first"), "8");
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
  await userEvent.type(screen.getByLabelText("Interest needed first"), "4");
  await press("Save the draft");

  expect(changes).toEqual([]);
});

test("the checks follow what is typed", async () => {
  serve({ [LIST]: NEEDS, [PATH]: withOffers(DRAFT) });
  await openForm();
  preview().getByText("$10 is within the $10 that people pay.");
  preview().getByText(/Say in the text when you serve this/);
  preview().getByText("40 for 60 or more people who found nothing.");

  const price = screen.getByLabelText("Price");
  await userEvent.clear(price);
  preview().getByText(/Without a price they can’t tell/);
  await userEvent.type(price, "12.50");
  preview().getByText("$12.50 is $2.50 more than people pay.");
  await userEvent.clear(screen.getByLabelText("Places"));
  await userEvent.type(screen.getByLabelText("Places"), "80");
  preview().getByText(/^80 may be more than you need/);
});

test("a price that is none is not sent", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: withOffers(DRAFT) }, changes);
  await openForm();
  const price = screen.getByLabelText("Price");
  await userEvent.clear(price);
  await userEvent.type(price, "cheap");
  preview().getByText(/This is no price yet/);
  await press("Save the draft");

  screen.getByText(/Write a price such as 12 or 12.50/);
  expect(document.activeElement).toBe(price);
  expect(price.getAttribute("aria-invalid")).toBe("true");
  expect(changes).toEqual([]);
});

test("without a need, somebody chooses one, their own first", async () => {
  serve({});
  open("/1/home");
  await userEvent.click(
    await screen.findByRole("link", { name: "New offer" }),
  );

  await screen.findByRole("heading", {
    name: "Which need do you want to serve?",
  });
  const [first] = within(screen.getByRole("main")).getAllByRole("link");
  expect(first?.textContent).toMatch(/^Food and meals/);
  await userEvent.click(first as HTMLElement);
  await screen.findByLabelText("Title");
});

test("a need that is gone can’t be answered", async () => {
  serve({});
  open("/1/offers/new/gone");

  await screen.findByRole("heading", { name: "You can’t open this page" });
});

test("a business without an address can’t offer anything", async () => {
  serve({ [PATH]: { ...OFFERS, location_ids: [] } });
  open("/1/offers/new");

  await screen.findByRole("heading", {
    name: "This business has no address yet",
  });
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
