import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import { COFFEE, NOODLE_BAR, open, serve } from "./testing/server";

const BOTH = { businesses: [COFFEE, NOODLE_BAR] };

test("somebody sees the own businesses with the role", async () => {
  serve({ "/me/businesses": BOTH });
  open("/");

  await screen.findByRole("heading", { name: "Your businesses" });
  expect(
    screen.getAllByRole("listitem").map((item) => item.textContent),
  ).toEqual(["Invented Corner CoffeeManager", "Invented Noodle BarOwner"]);
});

test("a role without the permission sees no business", async () => {
  serve({
    "/me/businesses": {
      businesses: [{ ...NOODLE_BAR, role: "staff", permissions: [] }],
    },
  });
  open("/");

  await screen.findByRole("heading", { name: "You can’t open this page" });
  expect(screen.queryByText("Invented Noodle Bar")).toBeNull();
});

test("an unknown page is not found", async () => {
  serve({});
  open("/7/nothing");

  await screen.findByRole("heading", { name: "You can’t open this page" });
});

test("somebody who is signed out can sign in", async () => {
  serve({ "/me/businesses": 401 });
  open("/");

  const link = await screen.findByRole("link", { name: "Sign in" });
  expect(link.getAttribute("href")).toBe("/login");
});

test("an error can be tried again", async () => {
  let isDown = true;
  serve({ "/me/businesses": () => (isDown ? 500 : BOTH) });
  open("/");

  await screen.findByRole("heading", { name: "This page did not load" });
  isDown = false;
  await userEvent.click(screen.getByRole("button", { name: "Load it again" }));
  await screen.findByText("Invented Noodle Bar");
});

test("invented data is named, and only then", async () => {
  serve({});
  const { unmount } = open("/");
  await screen.findByText("Invented data.");
  unmount();

  serve({
    "/me/businesses": { businesses: [{ ...COFFEE, is_synthetic: false }] },
  });
  open("/");
  await screen.findByRole("heading", { name: "Your businesses" });
  expect(screen.queryByText("Invented data.")).toBeNull();
});

test("the page has no known accessibility problems", async () => {
  serve({ "/me/businesses": BOTH });
  const { container } = open("/");
  await screen.findByRole("heading", { name: "Your businesses" });

  const { violations } = await axe.run(container, {
    // Colors need a real browser.
    rules: { "color-contrast": { enabled: false } },
  });
  expect(violations).toEqual([]);
});
