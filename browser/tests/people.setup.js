import { expect, test } from "@playwright/test";

import { cookiesOf, PEOPLE } from "./people.js";

// Once for all tests, as the demo lets nobody sign in all the time.
for (const name of PEOPLE) {
  test(`sign in as ${name}`, async ({ page }) => {
    await page.goto("/login");
    await page
      .getByRole("button", { name: new RegExp(`^Continue as ${name}`) })
      .click();
    // People of a business start in the portal, or where they were last.
    await expect(page).toHaveURL(/\/(dashboard|business.*)$/);
    await page.context().storageState({ path: cookiesOf(name) });
  });
}
