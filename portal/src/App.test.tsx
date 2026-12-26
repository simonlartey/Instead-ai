import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import {
  CATALOG,
  COFFEE,
  me,
  NOODLE_BAR,
  open,
  PAGE,
  serve,
} from "./testing/server";

const LIST = "/businesses/1/opportunities";

test("somebody with one business sees its list at once", async () => {
  serve({ [LIST]: PAGE });
  open("/");

  await screen.findByRole("heading", { name: /What people can’t find in/ });
  // In the sidebar, and beside the menu of a phone.
  expect(screen.getAllByText("Invented Noodle Bar")).toHaveLength(2);
  expect(screen.queryByRole("combobox", { name: "Business" })).toBeNull();
});

test("somebody with two businesses chooses, and can change", async () => {
  const asked = serve({
    "/me/businesses": me([COFFEE, NOODLE_BAR]),
    [LIST]: PAGE,
    "/businesses/3/opportunities": { ...PAGE, total: 5 },
  });
  open("/");

  await userEvent.click(
    await screen.findByRole("link", { name: "Invented Noodle Bar" }),
  );
  await screen.findByText("2 needs");

  await userEvent.selectOptions(
    screen.getByRole("combobox", { name: "Business" }),
    "Invented Corner Coffee",
  );
  await screen.findByText("5 needs");
  expect(asked).toEqual(["/me/businesses", LIST, LIST.replace("1", "3")]);
});

test("a role without the permission sees no business", async () => {
  serve({
    "/me/businesses": me([{ ...NOODLE_BAR, role: "staff", permissions: [] }]),
  });
  open("/");

  await screen.findByRole("heading", { name: "You can’t open this page" });
  expect(screen.queryByText("Invented Noodle Bar")).toBeNull();
});

test.each(["/7/opportunities", "/1/nothing", "/1/opportunities/x/y"])(
  "%s is not found",
  async (path) => {
    serve({});
    open(path);

    await screen.findByRole("heading", { name: "You can’t open this page" });
  },
);

test("somebody who is signed out can sign in", async () => {
  serve({ "/me/businesses": 401 });
  open("/");

  const link = await screen.findByRole("link", { name: "Sign in" });
  expect(link.getAttribute("href")).toBe("/login");
});

test("the parts of the portal are one click away", async () => {
  const asked = serve({
    "/me/businesses": me([COFFEE, NOODLE_BAR]),
    [LIST]: PAGE,
    "/businesses/1/catalog": CATALOG,
    "/businesses/3/catalog": CATALOG,
  });
  open("/1/opportunities");

  await userEvent.click(
    await screen.findByRole("link", { name: "What you offer" }),
  );
  await screen.findByRole("heading", { name: /What .* offers/ });
  expect(
    screen
      .getByRole("link", { name: "What you offer" })
      .getAttribute("aria-current"),
  ).toBe("page");

  // Changing the business stays in the same part.
  await userEvent.selectOptions(
    screen.getByRole("combobox", { name: "Business" }),
    "Invented Corner Coffee",
  );
  await waitFor(() => {
    expect(asked.at(-1)).toBe("/businesses/3/catalog");
  });
});

test("a part without the permission has no link", async () => {
  serve({
    "/me/businesses": me([
      { ...NOODLE_BAR, permissions: ["see_opportunities"] },
    ]),
    [LIST]: PAGE,
  });
  open("/1/opportunities");

  await screen.findByText("2 needs");
  expect(screen.queryByRole("link", { name: "What you offer" })).toBeNull();
});

test("an error can be tried again", async () => {
  let isDown = true;
  serve({ [LIST]: () => (isDown ? 500 : PAGE) });
  open("/1/opportunities");

  await screen.findByRole("heading", { name: "This page did not load" });
  isDown = false;
  await userEvent.click(screen.getByRole("button", { name: "Load it again" }));
  await screen.findByText("2 needs");
});

test("invented data is named on each page", async () => {
  serve({
    "/me/businesses": me([COFFEE, NOODLE_BAR]),
    [LIST]: PAGE,
  });

  for (const path of ["/", "/1/opportunities", "/7/opportunities"]) {
    const { unmount } = open(path);
    await waitFor(() => {
      expect(screen.getByText("Invented data.")).toBeDefined();
    });
    unmount();
  }
});
