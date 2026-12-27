import { expect, test as base } from "@playwright/test";

// Ada owns the Invented Noodle Bar, Ben works there, Cleo is a guest, and Dana is the admin.
export const PEOPLE = ["Ada", "Ben", "Cleo", "Dana"];

export const cookiesOf = (name) => `results/people/${name}.json`;

// The demo has no key for Google Maps, and the app says so.
const EXPECTED = "Google Maps is not configured";

/** Write down each problem that the browser reports for a page. */
const watch = (page, problems) => {
  page.on("pageerror", (error) => problems.push(`error: ${error.message}`));
  page.on("console", (message) => {
    // Also says so when the security headers refuse something.
    if (message.type() === "error" && !message.text().includes(EXPECTED)) {
      problems.push(`console: ${message.text()}`);
    }
  });
};

/**
 * Adds `as`, which opens a browser for one of the people. A test fails if
 * a page had an error, unless it says that it expects one.
 */
export const test = base.extend({
  problems: async ({}, use) => {
    const problems = [];

    await use(problems);
    expect(problems).toEqual([]);
  },

  // Each person may search ten times in a minute, so the two sizes use two.
  guest: async ({}, use, testInfo) => {
    await use(testInfo.project.name === "phone" ? "Ben" : "Cleo");
  },

  page: async ({ page, problems }, use) => {
    watch(page, problems);
    await use(page);
  },

  as: async ({ browser, contextOptions, problems }, use, testInfo) => {
    const { viewport, userAgent, isMobile, hasTouch, deviceScaleFactor, baseURL } =
      testInfo.project.use;
    const open = [];

    await use(async (name) => {
      const context = await browser.newContext({
        ...contextOptions,
        viewport,
        userAgent,
        isMobile,
        hasTouch,
        deviceScaleFactor,
        baseURL: baseURL ?? process.env.INSTEAD_URL ?? "http://localhost:8000",
        storageState: cookiesOf(name),
      });
      const page = await context.newPage();

      watch(page, problems);
      open.push(context);

      return page;
    });
    await Promise.all(open.map((context) => context.close()));
  },
});

export { expect };

export const isPhone = (page) => page.viewportSize().width < 700;

/** The button for the menu of a phone. Its name says what it does next. */
export const menuButton = (page) =>
  page.locator("[data-mobile-sidebar-toggle]");

/** Open the menu of a phone in the dashboard. */
export const openMenu = (page) => menuButton(page).click();

/** Open a view of the dashboard, on a phone through the menu. */
export const openView = async (page, name) => {
  if (isPhone(page)) {
    await menuButton(page).click();
  }

  await page
    .locator("#dashboard-sidebar")
    .getByRole("link", { name })
    .click();

  if (isPhone(page)) {
    // The menu stays until somebody taps beside it.
    await page.touchscreen.tap(page.viewportSize().width - 10, 400);
    await expect(menuButton(page)).toHaveAttribute("aria-expanded", "false");
  }
};

/** Open the list of businesses in the portal, with the way out of it. */
export const openBusinesses = async (page) => {
  await page.getByRole("button", { name: /^Invented/ }).click();
  await expect(
    page.getByRole("link", { name: "Add a business" }),
  ).toBeVisible();
};
