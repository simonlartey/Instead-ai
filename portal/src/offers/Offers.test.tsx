import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import type { OwnOffer, OffersPage } from "../api";
import { showOn } from "../testing/screen";
import { OFFERS, open, RESULTS, serve } from "../testing/server";
import { ACTIONS, describeState } from "./describe";

const PATH = "/businesses/1/offers";
const RESULTS_PATH = `${PATH}/2/results`;
const [DRAFT, RUNNING] = OFFERS.offers as [OwnOffer, OwnOffer];
const WAITING: OwnOffer = {
  ...DRAFT,
  id: 3,
  state: "collecting",
  actions: ["take_back", "cancel"],
  title: "Ramen for two",
  interest_goal: 8,
  collects_until: "2027-01-24T05:00:00+00:00",
};

function withOffers(...offers: OwnOffer[]): OffersPage {
  return { ...OFFERS, offers };
}

function press(name: string) {
  return userEvent.click(screen.getByRole("button", { name }));
}

/** The column beside the list. */
async function findDetails() {
  return within(
    await screen.findByRole("complementary", { name: "Details" }),
  );
}

test("offers are listed by state and compared by people", async () => {
  serve({
    [PATH]: withOffers(DRAFT, WAITING, RUNNING),
    [RESULTS_PATH]: RESULTS,
  });
  open("/1/offers");

  const list = within(await screen.findByRole("region", { name: "All offers" }));
  expect(
    list.getAllByRole("heading").map((group) => group.textContent),
  ).toEqual(["Live 1", "Your turn 1", "Waiting 1"]);
  expect(
    list.getAllByRole("link").map((offer) => offer.textContent),
  ).toEqual([
    "Noodle night Food and meals, late at night$109 of 40 claimed6 used" +
      "Ends Jan 2, 2027",
    "Late $10 menu Food and meals, late at night$1040 placesDraft" +
      "Runs for 14 days",
    "Ramen for two Food and meals, late at night$10" +
      "Needs 8 people, fewer than 5 so farUntil Jan 23, 2027",
  ]);
  expect(
    screen.getByRole("link", { name: /^Noodle night Live/ }).textContent,
  ).toBe("Noodle night Live15+ told9 claimed6 used");
});

test("the results show people and the need, but claim no cause", async () => {
  serve({ [RESULTS_PATH]: RESULTS });
  open("/1/offers/2");

  const details = await findDetails();
  await details.findByRole("img", {
    name:
      "Asked for it: 20+ before, 15+ after. " +
      "Found nothing: 15+ before, 5+ after. " +
      // Not zero, because nobody can know.
      "Found something: Under 5 before, 10+ after",
  });
  details.getByText("This is no proof.");
  expect(details.getByText("Told in Instead").nextSibling?.textContent).toBe(
    "15+ ",
  );
  details.getByText("of 9 who claimed");
  expect(
    details.getByRole("link", { name: /^Food and meals|late/ }),
  ).toBeDefined();
});

test.each([
  [{ after: null, is_too_early: true }, /compare them from December 19, 2026/],
  [{ after: null }, /counted in the weeks after it/],
  [{ before: null }, /counted in the weeks before it/],
  [{ before: null, after: null }, /weeks before or after it/],
])("weeks that can’t be compared are said: %o", async (need, text) => {
  serve({
    [RESULTS_PATH]: { ...RESULTS, need: { ...RESULTS.need, ...need } },
  });
  open("/1/offers/2");

  const details = await findDetails();
  await details.findByText(text);
  expect(details.queryByRole("img")).toBeNull();
});

test("the old address of the results still works", async () => {
  serve({ [RESULTS_PATH]: RESULTS });
  open("/1/offers/2/results");

  const details = await findDetails();
  await details.findByRole("heading", { name: "Noodle night" });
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
  open("/1/offers/2");
  const details = await findDetails();
  details.getByText("It runs until Jan 2, 2027.");
  // Only a draft can change.
  expect(screen.queryByRole("link", { name: "Change" })).toBeNull();

  await press("End it now");
  expect(document.activeElement?.textContent).toBe("Not now");
  expect(changes).toEqual([]);
  await press("Yes, end it");

  await screen.findByText("The offer has ended.");
  await waitFor(() => {
    expect(screen.queryByRole("button", { name: "End it now" })).toBeNull();
  });
  expect(changes[0]?.body).toEqual({ action: "end", version: 3 });
});

test("somebody else was faster", async () => {
  const reason = "Somebody changed this in the meantime. Load it again.";
  serve({
    [PATH]: withOffers(DRAFT),
    [`POST ${PATH}/1/actions`]: { status: 409, reason },
  });
  open("/1/offers");
  await screen.findByRole("region", { name: "All offers" });
  await press("Finish this draft");
  await press("Yes, it is final");

  await screen.findByText(new RegExp(reason));
  expect(screen.getByRole("button", { name: "Load it again" })).toBeDefined();
});

test("a draft that was sent back says why", async () => {
  serve({
    [PATH]: withOffers({ ...DRAFT, review_note: "Say what is in the bowl." }),
  });
  open("/1/offers");

  await screen.findByText(/Say what is in the bowl/);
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
  ).toBe("It needs 8 people who want it, by Jan 23, 2027.");
});

test("the number of people who want it is never a small one", async () => {
  serve({
    [PATH]: withOffers(WAITING, { ...WAITING, id: 9, interested_at_least: 5 }),
  });
  open("/1/offers/3");
  const details = await findDetails();
  details.getByText(/^Fewer than 5 people want it/);
  screen.getByText("Needs 8 people, 5+ so far");
});

test("a long list is cut until somebody asks", async () => {
  const many = Array.from({ length: 8 }, (_, id) => ({ ...RUNNING, id }));
  serve({ [PATH]: withOffers(...many) });
  open("/1/offers");

  const list = within(await screen.findByRole("region", { name: "All offers" }));
  expect(list.getAllByRole("link")).toHaveLength(6);
  await press("Show all 8");
  await press("Compare all 8");
  expect(screen.getAllByRole("link", { name: /^Noodle night/ })).toHaveLength(
    16,
  );
});

test("a business without offers is sent to the needs", async () => {
  serve({ [PATH]: withOffers() });
  open("/1/offers");

  await screen.findByRole("heading", { name: "You have no offers yet" });
  screen.getByRole("link", { name: "Choose a need" });
});

test("an offer that is gone is not found", async () => {
  serve({});
  open("/1/offers/77");

  await screen.findByRole("heading", { name: "You can’t open this page" });
});

test.each(["laptop", "phone"] as const)(
  "the page has no known accessibility problems on a %s",
  async (device) => {
    showOn(device);
    serve({ [RESULTS_PATH]: RESULTS });
    const { container } = open("/1/offers/2");
    await screen.findByText("This is no proof.");

    const { violations } = await axe.run(container, {
      // Colors need a real browser.
      rules: { "color-contrast": { enabled: false } },
    });
    expect(violations).toEqual([]);
  },
);
