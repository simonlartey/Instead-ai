import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import {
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
    screen.getByRole<HTMLSelectElement>("combobox", { name: "Business" }).value,
  ).toBe("3");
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

  await userEvent.selectOptions(
    await screen.findByRole("combobox", { name: "Business" }),
    "Invented Corner Coffee",
  );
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

  await userEvent.selectOptions(
    await screen.findByRole("combobox", { name: "Business" }),
    "Invented Corner Coffee",
  );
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

test("the menu of a phone opens, and closes again", async () => {
  serve({ "/me/businesses": me(BOTH), ...LISTS });
  open("/1/opportunities");
  await screen.findByText("2 needs");

  await userEvent.click(screen.getByRole("button", { name: "Open menu" }));
  const button = screen.getByRole("button", { name: "Close menu" });
  expect(button.getAttribute("aria-expanded")).toBe("true");
  expect(document.activeElement?.textContent).toBe("Personal");

  await userEvent.keyboard("{Escape}");
  expect(button.getAttribute("aria-expanded")).toBe("false");
  expect(document.activeElement).toBe(button);

  // So does a part, also the one that is open already.
  await userEvent.click(button);
  await userEvent.click(
    screen.getByRole("link", { name: "What people can’t find" }),
  );
  expect(button.getAttribute("aria-expanded")).toBe("false");

  // And another page.
  await userEvent.click(button);
  await userEvent.selectOptions(
    screen.getByRole("combobox", { name: "Business" }),
    "Invented Corner Coffee",
  );
  await waitFor(() => {
    expect(button.getAttribute("aria-expanded")).toBe("false");
  });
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
