import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";

import type {
  CatalogPage,
  DemandPage,
  EvidencePage,
  Me,
  MyBusiness,
  OffersPage,
  OpportunityPage,
  RedeemedOffer,
  ResultsPage,
  TeamPage,
} from "../api";
import { App } from "../App";
import catalog from "./catalog.json";
import demand from "./demand.json";
import evidence from "./evidence.json";
import offers from "./offers.json";
import example from "./page.json";
import results from "./results.json";
import team from "./team.json";

export const PAGE = example as OpportunityPage;
export const EVIDENCE = evidence as EvidencePage;

export const CATALOG = catalog as CatalogPage;
export const DEMAND = demand as DemandPage;
export const OFFERS = offers as OffersPage;
export const RESULTS = results as ResultsPage;
export const TEAM = team as TeamPage;

/** The first part of the needs, and the only one here. */
export const LIST = "/businesses/1/opportunities?limit=50";

export const NOODLE_BAR: MyBusiness = {
  id: 1,
  name: "Invented Noodle Bar",
  is_synthetic: true,
  role: "owner",
  permissions: [
    "edit_catalog",
    "manage_offers",
    "manage_team",
    "redeem_offers",
    "see_opportunities",
  ],
};
export const COFFEE: MyBusiness = {
  ...NOODLE_BAR,
  id: 3,
  name: "Invented Corner Coffee",
  role: "manager",
  permissions: [
    "edit_catalog",
    "manage_offers",
    "redeem_offers",
    "see_opportunities",
  ],
};

/** What the portal is told about the person who is signed in. */
export function me(
  businesses: MyBusiness[],
  last_business_id: number | null = null,
): Me {
  return {
    businesses,
    last_business_id,
    account: { name: "Ada Example", email: "ada.example@demo.invalid" },
  };
}

/** An error with the reason that the server gives. */
interface Refusal {
  status: number;
  reason: string;
}

/** An answer, or the status of an error. */
type Answer =
  | Me
  | CatalogPage
  | DemandPage
  | EvidencePage
  | OffersPage
  | OpportunityPage
  | ResultsPage
  | TeamPage
  | { offer: RedeemedOffer }
  | number;

/** A change that was sent. */
interface Change {
  method: string;
  path: string;
  body: unknown;
}

export const remembered: unknown[] = [];

/**
 * Answer each path from `answers`, and return the list of requests.
 *
 * A path is read, unless it starts with a method, as in "PUT /x". What is
 * sent with those is added to `changes`. The last business is only a memory
 * beside all that, so it is kept in `remembered`.
 */
export function serve(
  answers: Record<string, Answer | Refusal | (() => Answer | Refusal)>,
  changes: Change[] = [],
) {
  const asked: string[] = [];
  remembered.length = 0;
  // The pages share the data of a business, so each test has all of it.
  const all: typeof answers = {
    "/me/businesses": me([NOODLE_BAR]),
    ...Object.fromEntries(
      [1, 3].flatMap((id): [string, Answer][] => [
        [LIST.replace("1", String(id)), PAGE],
        [`/businesses/${id}/demand`, DEMAND],
        [`/businesses/${id}/catalog`, CATALOG],
        [`/businesses/${id}/offers`, OFFERS],
      ]),
    ),
    ...answers,
  };

  vi.stubGlobal("fetch", (url: string, options: RequestInit = {}) => {
    const address = url.replace("/api/v1", "");
    const { method, body } = options;
    const path = method === undefined ? address : `${method} ${address}`;

    if (address === "/me/workspace") {
      remembered.push(JSON.parse(body as string));

      return Promise.resolve(new Response(null, { status: 204 }));
    }

    asked.push(path);

    if (method !== undefined) {
      changes.push({
        method,
        path: address,
        body:
          typeof body === "string" ? (JSON.parse(body) as unknown) : undefined,
      });
    }

    const found = all[path] ?? 404;
    const answer = typeof found === "function" ? found() : found;

    if (typeof answer === "object" && "reason" in answer) {
      return Promise.resolve(
        Response.json(
          { error: { message: answer.reason } },
          { status: answer.status },
        ),
      );
    }

    return Promise.resolve(
      typeof answer === "number"
        ? new Response(answer === 204 ? null : "{}", { status: answer })
        : Response.json(answer),
    );
  });

  return asked;
}

export function open(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

/** Go to another business in the menu under the name of this one. */
export async function changeBusiness(from: RegExp, to: RegExp) {
  await userEvent.click(await screen.findByRole("button", { name: from }));
  await userEvent.click(screen.getByRole("link", { name: to }));
}
