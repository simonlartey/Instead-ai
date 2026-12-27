import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import { me, NOODLE_BAR, open, serve } from "../testing/server";

const PATH = "POST /businesses/1/redemptions";
const STAFF = me([
  { ...NOODLE_BAR, role: "staff", permissions: ["redeem_offers"] },
]);
const NOODLES = {
  offer: { title: "Late noodles", details: "A bowl.", price_cents: 1000 },
};

async function take(code: string) {
  await userEvent.type(await screen.findByLabelText("Code"), code);
  await press();
}

async function press() {
  await userEvent.click(
    screen.getByRole("button", { name: "Take this code" }),
  );
}

test("staff start here, and have no other part", async () => {
  serve({ "/me/businesses": STAFF });
  open("/");

  await screen.findByRole("heading", { name: "Enter the customer’s code" });
  const parts = within(
    screen.getByRole("navigation", { name: "Business" }),
  );
  expect(parts.getAllByRole("link")).toHaveLength(1);
});

test("a good code says what to hand out", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: NOODLES }, changes);
  open("/1/redeem");
  await take("k7qf-29mx");

  const shown = await screen.findByRole("region", { name: "Hand this out" });
  expect(shown.textContent).toContain("Late noodles");
  expect(shown.textContent).toContain("$10");
  expect(document.activeElement).toBe(shown);
  expect(changes[0]?.body).toMatchObject({ code: "K7QF-29MX" });
  // Ready for the next person.
  expect(screen.getByLabelText<HTMLInputElement>("Code").value).toBe("");
});

test("what was taken stays on the page, and the code only in part", async () => {
  serve({ [PATH]: NOODLES });
  open("/1/redeem");
  screen.getByRole("status");
  await screen.findByText(/appear here until you leave/);
  await take("K7QF29MX");
  await screen.findByRole("region", { name: "Hand this out" });
  await take("ABCD2345");

  const details = within(
    screen.getByRole("complementary", { name: "Details" }),
  );
  await details.findByText(/ending in 2345/);
  details.getByText(/ending in 29MX/);
  expect(details.queryByText(/K7QF/)).toBeNull();
});

test("half a code is not sent", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: NOODLES }, changes);
  open("/1/redeem");
  await take("k7q");

  expect(screen.getByLabelText<HTMLInputElement>("Code").value).toBe("K7Q");
  expect(changes).toEqual([]);
});

test("a used code hands out nothing", async () => {
  let isUsed = false;
  serve({
    [PATH]: () =>
      isUsed ? { status: 409, reason: "This code was already used." } : NOODLES,
  });
  open("/1/redeem");
  await take("K7QF29MX");
  await screen.findByRole("region", { name: "Hand this out" });

  isUsed = true;
  await take("K7QF29MX");
  const problem = await screen.findByRole("alert");
  expect(problem.textContent).toContain("already used");
  // What was good before is not shown next to it.
  expect(screen.queryByRole("region", { name: "Hand this out" })).toBeNull();
  expect(document.activeElement).toBe(screen.getByLabelText("Code"));
});

test("a lost answer is asked again with the same ID", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  let isDown = true;
  serve({ [PATH]: () => (isDown ? 503 : NOODLES) }, changes);
  open("/1/redeem");
  await take("K7QF29MX");
  await screen.findByRole("alert");

  isDown = false;
  await press();
  await screen.findByRole("region", { name: "Hand this out" });
  await take("ABCD2345");
  await screen.findByRole("region", { name: "Hand this out" });

  const ids = changes.map(({ body }) => (body as { request_id: string }).request_id);
  expect(ids[0]).toBe(ids[1]);
  expect(ids[2]).not.toBe(ids[1]);
});

test("the page is accessible", async () => {
  serve({ [PATH]: NOODLES });
  open("/1/redeem");
  await take("K7QF29MX");
  await screen.findByRole("region", { name: "Hand this out" });

  const result = await axe.run(document.body, {
    // jsdom draws nothing, so colors can't be measured.
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(result.violations.map(({ id }) => id)).toEqual([]);
});
