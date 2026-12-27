import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import {
  CATALOG,
  changeBusiness,
  COFFEE,
  LIST,
  me,
  NOODLE_BAR,
  open,
  PAGE,
  serve,
} from "./testing/server";

test("somebody with one business sees its list at once", async () => {
  serve({ [LIST]: PAGE });
  open("/");

  await screen.findByRole("heading", { name: "Needs you" });
  expect(
    screen.getByRole("button", { name: /^Invented Noodle Bar/ }),
  ).toBeDefined();
});

test("somebody with two businesses chooses, and can change", async () => {
  const asked = serve({
    "/me/businesses": me([COFFEE, NOODLE_BAR]),
    [LIST]: PAGE,
    [LIST.replace("1", "3")]: {
      ...PAGE,
      opportunities: PAGE.opportunities.slice(1),
    },
  });
  open("/");

  await userEvent.click(
    await screen.findByRole("link", { name: /^Invented Noodle Bar/ }),
  );
  await screen.findByRole("link", { name: /^Personal care/ });

  await changeBusiness(/^Invented Noodle Bar/, /^Invented Corner Coffee/);
  await waitFor(() => {
    expect(screen.queryByRole("link", { name: /^Personal care/ })).toBeNull();
  });
  await screen.findByRole("link", { name: /^Food and meals/ });
  expect(asked.filter((path) => path.includes("opportunities?"))).toEqual([
    LIST,
    LIST.replace("1", "3"),
  ]);
});

test("the address of a business opens its first page", async () => {
  serve({ "/me/businesses": me([COFFEE, NOODLE_BAR], NOODLE_BAR.id) });
  open("/3");

  await screen.findByRole("link", { current: "page" });
  expect(
    screen.getByRole("button", { name: /^Invented Corner Coffee/ }),
  ).toBeDefined();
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
    await screen.findByRole("link", { name: "Catalog" }),
  );
  await screen.findByRole("heading", { name: "What you sell" });
  expect(
    screen
      .getByRole("link", { name: "Catalog" })
      .getAttribute("aria-current"),
  ).toBe("page");

  // Changing the business stays in the same part.
  await changeBusiness(/^Invented Noodle Bar/, /^Invented Corner Coffee/);
  await waitFor(() => {
    expect(asked).toContain("/businesses/3/catalog");
  });
  await screen.findByRole("heading", { name: "What you sell" });
});

test("a part without the permission has no link", async () => {
  serve({
    "/me/businesses": me([
      { ...NOODLE_BAR, permissions: ["see_opportunities"] },
    ]),
    [LIST]: PAGE,
  });
  open("/1/opportunities");

  await screen.findByText("2 unmet needs");
  expect(screen.queryByRole("link", { name: "Catalog" })).toBeNull();
});

test("an error can be tried again", async () => {
  let isDown = true;
  serve({ [LIST]: () => (isDown ? 500 : PAGE) });
  open("/1/opportunities");

  await screen.findByRole("heading", { name: "This page did not load" });
  isDown = false;
  await userEvent.click(screen.getByRole("button", { name: "Load it again" }));
  await screen.findByText("2 unmet needs");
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
