// The personal and the business workspace, and the way between them.

import { expect, isPhone, openMenu, test } from "./people.js";

const workspaces = (page) =>
  page.getByRole("navigation", { name: "Workspace" });

/** Go to the other workspace, as a person does. */
const switchTo = async (page, name) => {
  if (isPhone(page)) {
    await openMenu(page);
  }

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

    if (isPhone(page)) {
      await openMenu(page);
    }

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

  if (isPhone(ada)) {
    await openMenu(ada);
  }

  const selector = ada.getByRole("combobox", { name: "Business" });
  const names = await selector.locator("option").allInnerTexts();
  const other = names.find((name) => name !== "Invented Noodle Bar");

  expect(names.length).toBeGreaterThan(1);
  await selector.selectOption(other);
  await expect(ada).toHaveURL(/\/business\/(?!1\/)\d+\/catalog$/);
  await expect(
    ada.getByRole("heading", { name: `What ${other} offers` }),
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

test("the menu of the portal keeps the page behind it out of reach", async ({
  as,
}) => {
  const ada = await as("Ada");

  await ada.goto("/business/1/offers");
  await expect(ada.getByRole("heading", { level: 1 })).toBeVisible();
  test.skip(!isPhone(ada), "The sidebar of a laptop is always open.");

  await expect(workspaces(ada)).toBeHidden();
  await openMenu(ada);
  await expect(workspaces(ada)).toBeVisible();
  await expect(ada.locator("[inert]").getByRole("main")).toBeAttached();
  await ada.keyboard.press("Escape");
  await expect(workspaces(ada)).toBeHidden();
  await expect(ada.getByRole("button", { name: "Open menu" })).toBeFocused();
});
