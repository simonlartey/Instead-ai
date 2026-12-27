import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import { showOn } from "./testing/screen";
import {
  CATALOG,
  changeBusiness,
  COFFEE,
  me,
  NOODLE_BAR,
  open,
  PAGE,
  remembered,
  serve,
} from "./testing/server";

const BOTH = [COFFEE, NOODLE_BAR];
const LISTS = {
  "/businesses/1/opportunities": PAGE,
  "/businesses/3/opportunities": PAGE,
};

test("the personal workspace is one link away", async () => {
  serve({});
  open("/");

  const workspaces = within(
    await screen.findByRole("navigation", { name: "Workspace" }),
  );
  const personal = workspaces.getByRole("link", { name: "Personal" });
  const business = workspaces.getByRole("link", { name: "Business" });

  expect(personal.getAttribute("href")).toBe("/dashboard");
  expect(personal.getAttribute("aria-current")).toBeNull();
  expect(business.getAttribute("aria-current")).toBe("true");
});

test("the portal opens in the last business", async () => {
  serve({ "/me/businesses": me(BOTH, 3), ...LISTS });
  open("/");

  await screen.findByText("2 needs");
  expect(
    screen.getByRole("button", { name: /^Invented Corner Coffee/ }),
  ).toBeDefined();
});

test("a last business that can't be opened is passed over", async () => {
  serve({ "/me/businesses": me(BOTH, 7) });
  open("/");

  await screen.findByRole("heading", { name: "Your businesses" });
  expect(remembered).toEqual([]);
});

test("each change of the business is remembered", async () => {
  serve({ "/me/businesses": me(BOTH, 1), ...LISTS });
  open("/");

  await changeBusiness(/^Invented Noodle Bar/, /^Invented Corner Coffee/);
  await waitFor(() => {
    expect(remembered).toEqual([{ business_id: 1 }, { business_id: 3 }]);
  });
});

test("a part that the role can't open leads to one that it can", async () => {
  const staff = {
    ...COFFEE,
    role: "staff" as const,
    permissions: ["redeem_offers"],
  };
  serve({ "/me/businesses": me([staff, NOODLE_BAR]), ...LISTS });
  open("/1/opportunities");

  await changeBusiness(/^Invented Noodle Bar/, /^Invented Corner Coffee/);
  await screen.findByLabelText("Code");
  expect(screen.getByText("Staff")).toBeDefined();
});

test("somebody can see who is signed in, and sign out", async () => {
  serve({ "/businesses/1/opportunities": PAGE });
  open("/");

  await screen.findByText("ada.example@demo.invalid");
  const form = screen
    .getByRole("button", { name: "Sign out" })
    .closest("form");
  expect(form?.getAttribute("action")).toBe("/logout");
  expect(form?.method).toBe("post");
});

test("the menu of businesses closes with a key, a click and a choice", async () => {
  serve({ "/me/businesses": me(BOTH), ...LISTS });
  open("/1/opportunities");
  const button = await screen.findByRole("button", {
    name: /^Invented Noodle Bar/,
  });
  const isOpen = () => button.getAttribute("aria-expanded") === "true";

  await userEvent.click(button);
  expect(isOpen()).toBe(true);
  expect(
    screen
      .getByRole("link", { name: /^Invented Noodle Bar/ })
      .getAttribute("aria-current"),
  ).toBe("true");
  expect(
    screen.getByRole("link", { name: "Add a business" }).getAttribute("href"),
  ).toBe("/register-business");

  await userEvent.keyboard("{Escape}");
  expect(isOpen()).toBe(false);
  expect(document.activeElement).toBe(button);

  await userEvent.click(button);
  await userEvent.click(screen.getByRole("main"));
  expect(isOpen()).toBe(false);

  await userEvent.click(button);
  await userEvent.click(
    screen.getByRole("link", { name: /^Invented Corner Coffee/ }),
  );
  await screen.findByRole("button", { name: /^Invented Corner Coffee/ });
  expect(screen.queryByRole("link", { name: "Add a business" })).toBeNull();
});

test("a phone has its parts at the bottom, and settings under More", async () => {
  showOn("phone");
  serve({
    "/me/businesses": me(BOTH),
    ...LISTS,
    "/businesses/1/catalog": CATALOG,
  });
  open("/1/opportunities");
  const parts = within(
    await screen.findByRole("navigation", { name: "Business" }),
  );

  expect(parts.getAllByRole("link").map((link) => link.textContent)).toEqual([
    "Market",
    "Offers",
    "Redeem",
  ]);

  await userEvent.click(parts.getByRole("button", { name: "More" }));
  const more = within(screen.getByRole("dialog", { name: "More" }));
  await userEvent.click(more.getByRole("link", { name: "Catalog" }));
  await screen.findByRole("heading", { name: /What .* offers/ });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(
    screen.getByRole("button", { name: "More" }).getAttribute("aria-current"),
  ).toBe("true");
});

test("a phone changes the workspace and the business in one place", async () => {
  showOn("phone");
  serve({ "/me/businesses": me(BOTH), ...LISTS });
  open("/1/opportunities");
  await userEvent.click(
    await screen.findByRole("button", { name: "Invented Noodle Bar" }),
  );

  const sheet = within(
    screen.getByRole("dialog", { name: "Switch workspace" }),
  );
  expect(
    sheet.getByRole("link", { name: "Personal" }).getAttribute("href"),
  ).toBe("/dashboard");
  expect(sheet.getByRole("button", { name: "Sign out" })).toBeDefined();

  await userEvent.click(
    sheet.getByRole("link", { name: /^Invented Corner Coffee/ }),
  );
  await screen.findByRole("button", { name: "Invented Corner Coffee" });
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("staff need no bar for one part", async () => {
  showOn("phone");
  serve({
    "/me/businesses": me([
      { ...NOODLE_BAR, role: "staff", permissions: ["redeem_offers"] },
    ]),
  });
  open("/");

  await screen.findByLabelText("Code");
  expect(screen.queryByRole("navigation")).toBeNull();
});

test("the sidebar has no accessibility faults", async () => {
  serve({ "/me/businesses": me(BOTH), ...LISTS });
  const { container } = open("/1/opportunities");
  await screen.findByText("2 needs");

  const { violations } = await axe.run(container, {
    // Colors need a real browser. See browser/tests.
    rules: { "color-contrast": { enabled: false } },
  });
  expect(violations).toEqual([]);
});
