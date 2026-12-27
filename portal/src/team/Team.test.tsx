import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import { LIST, me, NOODLE_BAR, open, PAGE, serve, TEAM } from "../testing/server";

const PATH = "/businesses/1/members";
const ADA = "ada.example@demo.invalid";
const BEN = "ben.sample@demo.invalid";

async function openTeam() {
  open("/1/team");
  await screen.findByRole("heading", { name: "People" });
}

function person(email: string) {
  return within(screen.getByRole("article", { name: email }));
}

test("a role is changed, with the role that was seen", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: TEAM, [`PUT ${PATH}/2`]: 204 }, changes);
  await openTeam();
  expect(person(BEN).queryByRole("button", { name: /Save/ })).toBeNull();

  await userEvent.selectOptions(person(BEN).getByRole("combobox"), "Manager");
  await userEvent.click(person(BEN).getByRole("button", { name: /Save/ }));

  await screen.findByText(`The role of ${BEN} was changed.`);
  expect(document.activeElement).toBe(screen.getByRole("main"));
  expect(changes.map(({ body }) => body)).toEqual([
    { role: "manager", seen_role: "staff" },
  ]);
});

test("a person is added, as staff unless said otherwise", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  const reason = "Nobody with this email can be added.";
  let isKnown = false;
  serve(
    {
      [PATH]: TEAM,
      [`POST ${PATH}`]: () => (isKnown ? 201 : { status: 400, reason }),
    },
    changes,
  );
  await openTeam();
  const email = screen.getByLabelText<HTMLInputElement>("Email");
  await userEvent.type(email, "cleo.demo@demo.invalid");
  await userEvent.click(screen.getByRole("button", { name: "Add to the team" }));

  await screen.findByText(new RegExp(reason));
  expect(email.value).toBe("cleo.demo@demo.invalid");

  isKnown = true;
  await userEvent.click(screen.getByRole("button", { name: "Add to the team" }));
  await screen.findByText("Added: cleo.demo@demo.invalid.");
  expect(email.value).toBe("");
  expect(changes[1]?.body).toEqual({
    email: "cleo.demo@demo.invalid",
    role: "staff",
  });
});

test("removing asks first", async () => {
  const changes: Parameters<typeof serve>[1] = [];
  serve({ [PATH]: TEAM, [`DELETE ${PATH}/2?seen_role=staff`]: 204 }, changes);
  await openTeam();
  await userEvent.click(person(BEN).getByRole("button", { name: "Remove" }));
  expect(document.activeElement?.textContent).toBe("Keep them");
  expect(changes).toEqual([]);

  await userEvent.click(screen.getByRole("button", { name: "Remove them" }));
  await screen.findByText(`Removed: ${BEN}.`);
  expect(changes).toHaveLength(1);
});

test("the last owner is told why they can't leave", async () => {
  const reason = "A business needs an owner.";
  serve({
    [PATH]: TEAM,
    [`DELETE ${PATH}/1?seen_role=owner`]: { status: 409, reason },
  });
  await openTeam();
  await userEvent.click(person(ADA).getByRole("button", { name: "Leave" }));
  await userEvent.click(screen.getByRole("button", { name: "Leave it" }));

  await screen.findByText(new RegExp(reason));
});

test("an owner who becomes a manager goes on without the team", async () => {
  let permissions = NOODLE_BAR.permissions;
  serve({
    "/me/businesses": () => me([{ ...NOODLE_BAR, permissions }]),
    [LIST]: PAGE,
    [PATH]: TEAM,
    [`PUT ${PATH}/1`]: () => {
      permissions = ["edit_catalog", "see_opportunities"];
      return 204;
    },
  });
  await openTeam();
  await userEvent.selectOptions(person(ADA).getByRole("combobox"), "Manager");
  await userEvent.click(person(ADA).getByRole("button", { name: /Save/ }));

  await screen.findByRole("heading", { name: "Needs you" });
  expect(screen.getByRole("link", { name: "Catalog" })).toBeDefined();
  expect(screen.queryByRole("link", { name: "Team" })).toBeNull();
});

test("each role says what it may do", async () => {
  serve({ [PATH]: TEAM });
  await openTeam();

  const may = (task: string) =>
    within(screen.getByRole("row", { name: new RegExp(task) }))
      .getAllByRole("cell")
      .map((cell) => cell.textContent.includes("Yes"));
  // As staff, as a manager and as an owner.
  expect(may("Redeem codes")).toEqual([true, true, true]);
  expect(may("Edit the catalog")).toEqual([false, true, true]);
  expect(may("Manage the team")).toEqual([false, false, true]);
});

test("the page is accessible", async () => {
  serve({ [PATH]: TEAM });
  await openTeam();

  const result = await axe.run(document.body, {
    // jsdom draws nothing, so colors can't be measured.
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  expect(result.violations.map(({ id }) => id)).toEqual([]);
});
