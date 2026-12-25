import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import { OFFERS, open, RESULTS, serve } from "./testing/server";

const PATH = "/businesses/1/offers/8/results";

async function openResults() {
  open("/1/offers/8/results");
  await screen.findByRole("heading", { name: /What came of/ });
}

function readRow(name: string) {
  return within(screen.getByRole("row", { name: new RegExp(`^${name}`) }))
    .getAllByRole("cell")
    .map((cell) => cell.textContent);
}

test("a published offer leads to its results", async () => {
  const id = String(RESULTS.offer.id);
  serve({
    "/businesses/1/offers": OFFERS,
    [`/businesses/1/offers/${id}/results`]: RESULTS,
  });
  open("/1/offers");

  // A draft has none.
  const links = await screen.findAllByRole("link", {
    name: "See what came of it",
  });
  expect(links).toHaveLength(1);
  await userEvent.click(links[0] as HTMLElement);
  await screen.findByRole("heading", { name: /What came of/ });
});

test("people and the need are shown, but no cause is claimed", async () => {
  serve({ [PATH]: RESULTS });
  await openResults();

  expect(readRow("Were told")).toEqual(["15 or more"]);
  expect(readRow("Claimed")).toEqual(["9"]);
  expect(readRow("Came")).toEqual(["6 of the 9"]);
  expect(readRow("Found nothing")).toEqual(["15 or more", "5 or more"]);
  // Not zero, because nobody can know.
  expect(readRow("Found something")).toEqual(["Fewer than 5", "10 or more"]);
  expect(screen.getByText("This is no proof.")).toBeDefined();
});

test("it says when the four weeks are over", async () => {
  serve({
    [PATH]: {
      ...RESULTS,
      claimed: 0,
      came: 0,
      need: { ...RESULTS.need, after: null, is_too_early: true },
    },
  });
  await openResults();

  expect(screen.getByText(/Look again on December 19, 2026/)).toBeDefined();
  expect(readRow("Came")).toEqual(["0"]);
  expect(readRow("Asked")).toEqual(["20 or more"]);
});

test("weeks without data are not shown as zero", async () => {
  serve({
    [PATH]: { ...RESULTS, need: { ...RESULTS.need, before: null, after: null } },
  });
  await openResults();

  expect(screen.getByText(/weeks after it/)).toBeDefined();
  expect(screen.getByText(/weeks before it/)).toBeDefined();
  expect(screen.getAllByRole("table")).toHaveLength(1);
});

test("the page is accessible", async () => {
  serve({ [PATH]: RESULTS });
  await openResults();

  const result = await axe.run(document.body, {
    // jsdom draws nothing, so colors can't be measured.
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(result.violations.map(({ id }) => id)).toEqual([]);
});
