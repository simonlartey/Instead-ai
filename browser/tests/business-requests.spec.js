// Somebody asks for a new business, an admin checks it, and it is theirs.

import { expect, test } from "./people.js";

test("from a request to the business portal", async ({ as }, testInfo) => {
  const [cleo, dana] = [await as("Cleo"), await as("Dana")];
  const name = `Invented ${testInfo.project.name} Diner ${Date.now()}`;
  const mine = cleo.getByRole("article").filter({ hasText: name });
  const waiting = dana.getByRole("article").filter({ hasText: name });

  await test.step("Cleo looks for it, and asks to add it", async () => {
    await cleo.goto("/register-business");
    await cleo.getByLabel("Name of the business").fill(name);
    await cleo.getByRole("button", { name: "Find it" }).click();
    await cleo.getByLabel("Address").fill("1 Invented Street");
    await cleo.getByRole("button", { name: "Ask to add it" }).click();
    await expect(mine).toContainText("Waiting for us.");
  });

  let code;

  await test.step("Dana makes a code for the business", async () => {
    await dana.goto("/admin/businesses");
    await expect(waiting).toContainText("1 Invented Street");
    await expect(
      waiting.getByRole("button", { name: "Approve as owner" }),
    ).toHaveCount(0);
    await waiting.getByRole("button", { name: "Make a code" }).click();
    code = await waiting.locator("[data-code] strong").textContent();
    expect(code).toMatch(/^\w{4}-\w{4}$/);
  });

  await test.step("Cleo enters the code", async () => {
    await cleo.reload();
    await expect(mine).toContainText("Ask for it there");
    await expect(mine).not.toContainText(code);
    await mine.getByLabel("Code from the business").fill(code.toLowerCase());
    await mine.getByRole("button", { name: "Confirm" }).click();
    await expect(mine).toContainText("The code was right.");
  });

  await test.step("Dana approves it", async () => {
    await dana.reload();
    await waiting.getByLabel("Latitude").fill("44.55");
    await waiting.getByLabel("Longitude").fill("-69.63");
    await waiting.getByRole("button", { name: "Approve as owner" }).click();
    await expect(waiting).toHaveCount(0);
  });

  await test.step("Cleo owns it", async () => {
    await cleo.reload();
    await mine.getByRole("link", { name: "Open the business portal" }).click();
    await expect(cleo).toHaveURL(/\/business/);
    await expect(cleo.getByText(name).first()).toBeAttached();
  });
});

test("a business with an owner, and a request that ends", async ({ as }, testInfo) => {
  const cleo = await as("Cleo");
  const name = `Invented Snacks ${testInfo.project.name} ${Date.now()}`;

  await cleo.goto("/register-business");
  await cleo.getByLabel("Name of the business").fill("Noodle");
  await cleo.getByRole("button", { name: "Find it" }).click();
  await expect(
    cleo.getByRole("article").filter({ hasText: "Invented Noodle Bar" }),
  ).toContainText("This business has an owner.");

  await cleo.getByLabel("Name of the business").fill(name);
  await cleo.getByRole("button", { name: "Find it" }).click();
  await cleo.getByLabel("Address").fill("2 Invented Street");
  await cleo.getByRole("button", { name: "Ask to add it" }).click();
  await cleo
    .getByRole("button", { name: `Take back the request for ${name}` })
    .click();
  await expect(
    cleo.getByRole("article").filter({ hasText: name }),
  ).toContainText("You took this back.");
});
