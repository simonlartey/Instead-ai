// The way of an offer from the need to the counter, with three people who
// each have their own browser. infra/offer_story.py does it without one.

import { expect, openView, test } from "./people.js";

test("a need becomes an offer, a place and a visit", async ({ as }) => {
  test.setTimeout(90_000);

  const [ada, ben, cleo] = [await as("Ada"), await as("Ben"), await as("Cleo")];
  const title = `Late noodles ${Date.now()}`;
  const offers = cleo.locator("[data-my-offers-list]");
  const mine = offers.getByRole("listitem").filter({ hasText: title });
  const requests = cleo.locator("[data-requests-list]");

  const stop = async () => {
    await cleo.goto("/dashboard");
    await openView(cleo, /My Requests/);
    await cleo.waitForLoadState("networkidle");
    await cleo.locator("[data-offer-messages]").uncheck();

    const cancel = requests.getByRole("button", { name: /^Cancel/ });

    for (let left = await cancel.count(); left > 0; left -= 1) {
      await cancel.first().click();
      await expect(cancel).toHaveCount(left - 1);
    }
  };

  await test.step("Nothing is left of a run that failed", stop);

  await test.step("Cleo asks for a late meal", async () => {
    await cleo.getByLabel("What do you need?").selectOption("meals");
    await cleo.getByLabel("When?").selectOption("late_night");
    await cleo.getByRole("button", { name: "Save request" }).click();
    await expect(requests).toContainText(/meal/i);
    await cleo.locator("[data-offer-messages]").check();
    await expect(cleo.locator("[data-my-offers-message]")).not.toBeEmpty();
  });

  await test.step("Ada writes an offer for it and publishes it", async () => {
    // Without the number, it would be the business where Ada was last.
    await ada.goto("/business/1/opportunities");
    await ada
      .getByRole("row")
      .filter({ hasText: /meal/i })
      .filter({ hasText: /late/i })
      .getByRole("link")
      .first()
      .click();
    await ada.getByRole("link", { name: "Write an offer for this" }).click();
    await ada.getByLabel("Title").fill(title);
    await ada.getByLabel("What do people get?").fill("Soup and a hot tea.");
    await ada.getByLabel(/What one person pays/).fill("9.50");
    await ada.getByLabel("For how many people?").fill("3");
    await expect(
      ada.getByRole("region", { name: "What people will see" }),
    ).toContainText("$9.50");
    await ada.getByRole("button", { name: "Save the draft" }).click();

    const offer = ada.getByRole("article", { name: title });

    await offer.getByRole("button", { name: "Finish this draft" }).click();
    await offer.getByRole("button", { name: "Yes, it is final" }).click();
    await offer.getByRole("button", { name: "Publish" }).click();
    await offer.getByRole("button", { name: "Yes, publish it" }).click();
    await expect(ada.getByText("The offer is published.")).toBeVisible();
  });

  await test.step("Cleo is told, and claims a place", async () => {
    // The messenger looks for new work every two seconds.
    await expect(async () => {
      await cleo.reload();
      await expect(cleo.locator("[data-offer-count]")).not.toBeEmpty({
        timeout: 1000,
      });
    }).toPass({ timeout: 30_000 });
    await openView(cleo, /My Requests/);
    await mine.getByRole("button", { name: /^Claim a place/ }).click();
    await expect(mine).toContainText("Your place is kept");
    await mine.getByRole("button", { name: /^Show my code/ }).click();
  });

  await test.step("Ben takes the code once", async () => {
    const code = await mine.locator("[data-offer-code] strong").innerText();
    const take = ben.getByRole("button", { name: "Take this code" });

    await ben.goto("/business");
    await ben.getByLabel("Code").fill(code);
    await take.click();
    await expect(ben.getByText(/Hand this out/)).toBeVisible();
    await expect(ben.getByText(title)).toBeVisible();
  });

  await test.step("Ada sees what came of it, and ends it", async () => {
    const offer = ada.getByRole("article", { name: title });

    await offer.getByRole("link", { name: "See what came of it" }).click();
    await expect(
      ada.getByRole("heading", { name: `What came of “${title}”` }),
    ).toBeVisible();
    await expect(ada.getByText("1 of the 1")).toBeVisible();
    await ada.getByRole("link", { name: "All limited offers" }).click();
    await offer.getByRole("button", { name: "End it now" }).click();
    await offer.getByRole("button", { name: "Yes, end it" }).click();
    await expect(ada.getByText("The offer has ended.")).toBeVisible();
  });

  await test.step("Cleo stops, so that the next run is the same", stop);
});

test("a code that somebody made up is refused", async ({ as, problems }) => {
  const ben = await as("Ben");

  await ben.goto("/business");
  await ben.getByLabel("Code").fill("2222-2222");
  await ben.getByRole("button", { name: "Take this code" }).click();
  await expect(ben.getByRole("alert")).toBeVisible();
  // The browser itself reports the answer 404.
  expect(problems).toHaveLength(1);
  expect(problems.pop()).toContain("404");
});
