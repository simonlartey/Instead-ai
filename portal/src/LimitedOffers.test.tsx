import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import type { LimitedOffer, OffersPage } from "./api";
import { ACTIONS, describeState } from "./offers";
import { OFFERS, open, serve } from "./testing/server";

const PATH = "/businesses/1/offers";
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

  await press("End it now");
  expect(document.activeElement?.textContent).toBe("Not now");
  expect(changes).toEqual([]);
  await press("Yes, end it");

  await screen.findByText("The offer has ended.");
  await waitFor(() => {
    expect(screen.queryByRole("button")).toBeNull();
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

test("the page is accessible", async () => {
  serve({ [PATH]: OFFERS });
  await openOffers();

  const result = await axe.run(document.body, {
    // jsdom draws nothing, so colors can't be measured.
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(result.violations.map(({ id }) => id)).toEqual([]);
});
