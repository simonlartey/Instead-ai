// The personal and the business workspace, and the way between them.

import { expect, isPhone, openBusinesses, openMenu, test } from "./people.js";

const workspaces = (page) =>
  page.getByRole("navigation", { name: "Workspace" });

/** On a phone, the switch is behind the menu, or the name of the business. */
const showSwitch = async (page) => {
  if (isPhone(page)) {
    await (page.url().includes("/business/")
      ? openBusinesses(page)
      : openMenu(page));
  }
};

/** Go to the other workspace, as a person does. */
const switchTo = async (page, name) => {
  await showSwitch(page);

  await workspaces(page).getByRole("link", { name }).click();
  await expect(page).toHaveURL(
    name === "Personal" ? /\/dashboard$/ : /\/business\/\d+\/\w+$/,
  );
};

/** Wait until the server knows it, or the next sign-in could be too early. */
const remembered = (page) =>
  page.waitForResponse(
    (answer) =>
      answer.url().endsWith("/api/v1/me/workspace") && answer.status() === 204,
  );

const signIn = async (page, name) => {
  await page.goto("/login");
  await page
    .getByRole("button", { name: new RegExp(`^Continue as ${name}`) })
    .click();
};

test("from one workspace to the other without a sign-in", async ({ as }) => {
  const ada = await as("Ada");

  await ada.goto("/business/1/offers");
  await switchTo(ada, "Personal");
  await expect(ada.getByText(/^Hi! Tell me/)).toBeVisible();

  if (isPhone(ada)) {
    await openMenu(ada);
  }

  await expect(
    workspaces(ada).getByRole("link", { name: "Personal" }),
  ).toHaveAttribute("aria-current", "true");

  if (isPhone(ada)) {
    await ada.keyboard.press("Escape");
  }

  await switchTo(ada, "Business");
  // The same business as before, and not the question for one.
  await expect(ada).toHaveURL(/\/business\/1\//);
  await expect(ada.getByRole("heading", { level: 1 })).toBeVisible();
});

test("the next sign-in starts where Ada was last", async ({ page }) => {
  await signIn(page, "Ada");

  for (const [address, start] of [
    ["/dashboard", /\/dashboard$/],
    ["/business/1/team", /\/business\/1\/\w+$/],
  ]) {
    const known = remembered(page);

    await page.goto(address);
    await known;

    await showSwitch(page);

    if (address === "/dashboard") {
      await page.locator("[data-profile-menu-trigger]").click();
    }

    await page
      .getByRole("button", { name: "Sign out" })
      .or(page.getByRole("menuitem", { name: "Sign out" }))
      .click();
    await expect(page).not.toHaveURL(new RegExp(address));
    await signIn(page, "Ada");
    await expect(page).toHaveURL(start);
  }
});

test("Ada changes between two businesses", async ({ as }) => {
  const ada = await as("Ada");

  await ada.goto("/business/1/catalog");

  await openBusinesses(ada);
  await ada.getByRole("link", { name: /^Invented (?!Noodle Bar)/ }).click();
  await expect(ada).toHaveURL(/\/business\/(?!1\/)\d+\/catalog$/);
  await expect(
    ada.getByRole("button", { name: /^Invented (?!Noodle Bar)/ }),
  ).toBeVisible();
});

// Cleo gets a business in another test.
test("Dana has no second workspace", async ({ as, problems }) => {
  const dana = await as("Dana");

  await dana.goto("/dashboard");
  await expect(dana.locator("#dashboard-sidebar")).toBeAttached();
  await expect(workspaces(dana)).toHaveCount(0);

  expect((await dana.goto("/business")).status()).toBe(404);
  // The browser itself reports the answer 404.
  expect(problems.splice(0)).toHaveLength(1);
});

test("the menu of the portal gives the focus back", async ({ as }) => {
  const ada = await as("Ada");

  await ada.goto("/business/1/offers");
  await expect(ada.getByRole("heading", { level: 1 })).toBeVisible();

  if (isPhone(ada)) {
    await expect(workspaces(ada)).toBeHidden();
  }

  await openBusinesses(ada);
  await expect(workspaces(ada)).toBeVisible();
  await ada.keyboard.press("Escape");
  await expect(ada.getByRole("link", { name: "Add a business" })).toBeHidden();
  await expect(ada.getByRole("button", { name: /^Invented/ })).toBeFocused();
});
