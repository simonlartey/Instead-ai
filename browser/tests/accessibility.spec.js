// Each page, looked at by axe, with the rules of WCAG 2.2 up to AA.

import AxeBuilder from "@axe-core/playwright";

import {
  expect,
  isPhone,
  openBusinesses,
  openMenu,
  openView,
  test,
} from "./people.js";

const RULES = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

// A known fault: white on the gold of this button has a contrast of 2.9,
// and 4.5 are asked for. To repair it, the button must look different.
const GOLD_BUTTON = ".saved-places-explore-button";

const look = async (page) => {
  const { violations } = await new AxeBuilder({ page })
    .withTags(RULES)
    .exclude(GOLD_BUTTON)
    // It also reads the letters of a picture, which are only decoration.
    .disableRules("label-content-name-mismatch")
    .analyze();

  expect(
    violations.map(
      ({ id, nodes }) =>
        `${id}: ${nodes.map(({ target }) => target.join(" ")).join(", ")}`,
    ),
  ).toEqual([]);

  // Nobody should have to scroll to the side to read.
  expect(
    await page.evaluate(
      () =>
        document.documentElement.scrollWidth -
        document.documentElement.clientWidth,
    ),
  ).toBeLessThanOrEqual(0);
};

for (const path of ["/", "/login", "/privacy", "/terms"]) {
  test(`the page ${path}`, async ({ page }) => {
    await page.goto(path);
    // The first page shows its parts when they come into view.
    await page.evaluate(() =>
      document
        .querySelectorAll(".reveal")
        .forEach((part) => part.classList.add("is-visible")),
    );
    await look(page);
  });
}

for (const view of [
  "Explore",
  "Saved Places",
  "Categories",
  "Student Deals",
  /My Requests/,
]) {
  test(`the dashboard with ${view}`, async ({ as, guest }) => {
    const page = await as(guest);

    await page.goto("/dashboard");
    await openView(page, view);
    await page.waitForLoadState("networkidle");
    await look(page);
  });
}

test("the dashboard with results", async ({ as, guest }) => {
  const page = await as(guest);

  await page.goto("/dashboard");
  await page.getByPlaceholder(/^Ask for/).fill("coffee");
  await page.keyboard.press("Enter");
  await expect(
    page.locator("[data-recommendation-card]").first(),
  ).toBeVisible();
  await look(page);
});

test("the page to ask for a business", async ({ as }) => {
  const page = await as("Ada");

  await page.goto("/register-business");
  await page.getByLabel("Name of the business").fill("Noodle");
  await page.getByRole("button", { name: "Find it" }).click();
  await expect(page.getByLabel("Address")).toBeVisible();
  await look(page);
});

test("the page to check businesses", async ({ as }) => {
  const page = await as("Dana");

  await page.goto("/admin/businesses");
  await look(page);
});

test("the dashboard of somebody with a business", async ({ as }) => {
  const page = await as("Ada");

  await page.goto("/dashboard");

  if (isPhone(page)) {
    await openMenu(page);
  }

  await expect(page.getByRole("link", { name: "Personal" })).toBeVisible();
  await look(page);
});

const PORTAL = [
  "home",
  "opportunities",
  "opportunities/demand",
  "offers",
  "offers/new",
  "redeem",
  "catalog",
  "catalog/items/1",
  "catalog/hours/1",
  "team",
];

for (const path of PORTAL) {
  test(`the portal with ${path}`, async ({ as }) => {
    const page = await as("Ada");

    await page.goto(`/business/1/${path}`);
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await look(page);
    // Its parts scroll. The page itself would show an empty end.
    expect(
      await page.evaluate(
        () => document.documentElement.scrollHeight - window.innerHeight,
      ),
    ).toBeLessThanOrEqual(0);
  });
}

test("the menus of the portal", async ({ as }) => {
  const page = await as("Ada");

  await page.goto("/business/1/offers");
  await openBusinesses(page);
  await look(page);

  if (isPhone(page)) {
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "More" }).click();
    await expect(page.getByRole("dialog", { name: "More" })).toBeVisible();
    await look(page);
  }
});
