// What people do on the dashboard, with invented places.

import { expect, isPhone, menuButton, openView, test } from "./people.js";

const cards = (page) => page.locator("[data-recommendation-card]");

const search = async (page, words) => {
  await page.getByPlaceholder(/^Ask for/).fill(words);
  await page.keyboard.press("Enter");
  await expect(cards(page).first()).toBeVisible();
};

const openDetails = async (page) => {
  if (isPhone(page)) {
    await page.getByRole("button", { name: "Open inspector" }).click();
  }
};

test("a search, a follow-up and filters", async ({ as, guest }) => {
  const page = await as(guest);

  await page.goto("/dashboard");
  await expect(page.getByText(/^Hi! Tell me/)).toBeVisible();
  await search(page, "coffee");

  const talk = page.locator("#dashboard-conversation");
  const messages = await talk.locator(":scope > *").count();

  await expect(talk).toContainText("coffee");
  await expect(page.locator("[data-search-feedback]")).toBeVisible();

  await search(page, "something cheaper");
  await expect(talk).toContainText("something cheaper");
  expect(await talk.locator(":scope > *").count()).toBeGreaterThan(messages);

  const nearby = page.locator('[data-filter="nearby"]');

  await nearby.click();
  await expect(nearby).toHaveAttribute("aria-pressed", "true");
  await page.locator('[data-filter="all"]').click();
  await expect(nearby).toHaveAttribute("aria-pressed", "false");
  await expect(cards(page).first()).toBeVisible();
});

test("details of a place, and saving it", async ({ as, guest }) => {
  const page = await as(guest);

  await page.goto("/dashboard");
  await search(page, "coffee");

  const name = await cards(page).first().getByRole("heading").innerText();

  await cards(page).first().click();
  await openDetails(page);
  await expect(page.locator("[data-place-name]")).toHaveText(name);
  await expect(page.locator("[data-place-address]")).not.toHaveText(
    "Address unavailable",
  );

  const save = page.locator(".place-primary-action[data-place-save-button]");

  await save.click();
  await expect(save).toHaveAttribute("aria-pressed", "true");

  await page.reload();
  await openView(page, "Saved Places");

  const saved = page.locator("[data-saved-places-list]");

  await expect(saved).toContainText(name);

  // Put it into a new list, and delete the list again.
  await page.locator("[data-new-saved-list]").click();
  await page.getByLabel("Name of the list").fill("Browser test");
  await page.getByRole("button", { name: "Create list" }).click();
  await expect(
    page.locator("[data-saved-lists]").getByRole("button", { name: /Browser test/ }),
  ).toHaveAttribute("aria-pressed", "true");
  await page.locator("[data-delete-saved-list]").click();
  await page.locator("[data-confirm-delete]").click();
  await expect(page.locator("[data-saved-lists]")).not.toContainText(
    "Browser test",
  );

  await saved.getByRole("button", { name: /remove/i }).first().click();
  await expect(saved).not.toContainText(name);
});

test("ideas, and a search from one of them", async ({ as, guest }) => {
  const page = await as(guest);

  await page.goto("/dashboard");
  await openView(page, "Categories");
  await expect(
    page.locator("[data-discovery-collection-places] > *").first(),
  ).toBeVisible();
  await page.locator("[data-discovery-mood-grid] button").first().click();
  await expect(cards(page).first()).toBeVisible();
});

test("student deals", async ({ as, guest }) => {
  const page = await as(guest);

  await page.goto("/dashboard");
  await openView(page, "Student Deals");
  await expect(page.locator("[data-student-deals-state-title]")).not.toHaveText(
    "Loading student deals",
  );
  await page.locator('[data-student-deal-filter="food"]').click();
  await expect(
    page.locator('[data-student-deal-filter="food"]'),
  ).toHaveAttribute("aria-pressed", "true");

  await page.locator("[data-open-deal-submission]").click();

  const form = page.getByRole("dialog");

  await expect(form).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(form).toBeHidden();
  await expect(page.locator("[data-open-deal-submission]")).toBeFocused();
});

test("the menus work with a keyboard", async ({ as, guest }) => {
  const page = await as(guest);

  await page.goto("/dashboard");

  if (isPhone(page)) {
    await menuButton(page).click();
  }

  const menu = page.locator("[data-profile-menu-trigger]");

  await menu.focus();
  await page.keyboard.press("Enter");
  await expect(menu).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("Escape");
  await expect(menu).toHaveAttribute("aria-expanded", "false");

  // On a phone the same key also closes the menu around it.
  await expect(isPhone(page) ? menuButton(page) : menu).toBeFocused();
});

test("a place to search near", async ({ as, guest }) => {
  const page = await as(guest);

  await page.goto("/dashboard");
  await page.locator("[data-location-selector]").click();
  await expect(page.locator("[data-location-panel]")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("[data-location-panel]")).toBeHidden();
});

test("a new search starts from nothing", async ({ as, guest }) => {
  const page = await as(guest);

  await page.goto("/dashboard");
  await search(page, "coffee");

  if (isPhone(page)) {
    await menuButton(page).click();
  }

  await page.locator("[data-new-chat-button]").click();
  await expect(cards(page)).toHaveCount(0);
  await expect(page.locator("#dashboard-conversation")).not.toContainText(
    "coffee",
  );
});

test("invented people can not delete their account", async ({ as, guest }) => {
  const page = await as(guest);

  await page.goto("/dashboard");
  await expect(page.locator("[data-delete-account]")).toHaveCount(0);
});

test("a stopped server is explained", async ({ as, guest, problems }) => {
  const page = await as(guest);

  await page.goto("/dashboard");
  await page.route("**/api/v1/search", (route) => route.abort());
  await page.getByPlaceholder(/^Ask for/).fill("coffee");
  await page.keyboard.press("Enter");
  await expect(page.locator("#dashboard-results-state")).toBeVisible();
  // The failed request itself.
  expect(problems.splice(0).length).toBeGreaterThan(0);
});
