import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import type { LimitedOffer, OffersPage } from "./api";
import { ACTIONS, describeState } from "./offers";
import { EVIDENCE, OFFERS, open, serve } from "./testing/server";

const PATH = "/businesses/1/offers";
const NEED = EVIDENCE.opportunity.id;
const EVIDENCE_PATH = `/businesses/1/opportunities/${NEED}`;
const [DRAFT, RUNNING] = OFFERS.offers as [LimitedOffer, LimitedOffer];

function withOffers(...offers: LimitedOffer[]): OffersPage {
  return { ...OFFERS, offers };
}

function press(name: string) {
  return userEvent.click(screen.getByRole("button", { name }));
}

async function openOffers() {
  open("/1/offers");
  await screen.findByRole("heading", { name: /Limited offers of/ });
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
    await screen.findByRole("link", { name: "Write an offer for this" }),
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
  await openOffers();
  await press("Change");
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
  await openOffers();
  await press("Change");
  await userEvent.type(screen.getByLabelText(/must want it first/), "4");
  await press("Save the draft");

  expect(changes).toEqual([]);
});

test("a step asks first", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  let isEnded = false;
  serve(
    {
      [PATH]: () =>
        withOffers(
          isEnded ? { ...RUNNING, state: "ended", actions: [] } : RUNNING,
        ),
      [`POST ${PATH}/2/actions`]: () => {
        isEnded = true;
        return 200;
      },
    },
    changes,
  );
  await openOffers();
  expect(screen.getByText(/It runs until January 2, 2027/)).toBeDefined();
  // Only a draft can change.
  expect(screen.queryByRole("button", { name: "Change" })).toBeNull();

  await press("End it now");
  expect(document.activeElement?.textContent).toBe("Not now");
  expect(changes).toEqual([]);
  await press("Yes, end it");

  await screen.findByText("The offer has ended.");
  await waitFor(() => {
    const main = within(screen.getByRole("main"));
    expect(main.queryByRole("button")).toBeNull();
  });
  expect(changes[0]?.body).toEqual({ action: "end", version: 3 });
});

test("somebody else was faster", async () => {
  const reason = "Somebody changed this in the meantime. Load it again.";
  serve({
    [PATH]: withOffers(DRAFT),
    [`POST ${PATH}/1/actions`]: { status: 409, reason },
  });
  await openOffers();
  await press("Finish this draft");
  await press("Yes, it is final");

  await screen.findByText(new RegExp(reason));
  expect(screen.getByRole("button", { name: "Load it again" })).toBeDefined();
});

test("a draft that was sent back says why", async () => {
  serve({
    [PATH]: withOffers({ ...DRAFT, review_note: "Say what is in the bowl." }),
  });
  await openOffers();

  expect(screen.getByText(/Say what is in the bowl/)).toBeDefined();
});

test("only a real offer is read by somebody first", () => {
  expect(ACTIONS.submit.ask(DRAFT, false)).toContain("reads it");
  expect(ACTIONS.submit.ask(DRAFT, true)).not.toContain("reads it");
  expect(ACTIONS.submit.ask({ ...DRAFT, interest_goal: 8 }, true)).toContain(
    "until 8 people",
  );
  expect(
    describeState(
      {
        ...DRAFT,
        state: "collecting",
        interest_goal: 8,
        collects_until: "2027-01-24T05:00:00+00:00",
      },
      OFFERS.time_zone,
    )[1],
  ).toBe("It needs 8 people who want it, by January 23, 2027.");
});

test("the number of people who want it is never a small one", async () => {
  const waiting = { ...DRAFT, state: "collecting", interest_goal: 8 } as const;
  serve({
    [PATH]: withOffers(waiting, { ...waiting, id: 9, interested_at_least: 5 }),
  });
  await openOffers();

  expect(screen.getByText("Fewer than 5 people")).toBeDefined();
  expect(screen.getByText("5 or more")).toBeDefined();
});

test("places are counted from the moment that it is published", async () => {
  serve({
    [PATH]: withOffers(DRAFT, {
      ...DRAFT,
      id: 9,
      state: "published",
      capacity: 40,
      places_taken: 7,
      published_at: "2026-12-20T17:00:00+00:00",
      ends_at: "2027-01-24T05:00:00+00:00",
    }),
  });
  await openOffers();

  expect(screen.getByText(String(DRAFT.capacity))).toBeDefined();
  expect(screen.getByText("7 of 40 taken")).toBeDefined();
});

test("the page and its form are accessible", async () => {
  serve({ [PATH]: OFFERS });
  await openOffers();
  await press("Change");

  const result = await axe.run(document.body, {
    // jsdom draws nothing, so colors can't be measured.
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(result.violations.map(({ id }) => id)).toEqual([]);
});
