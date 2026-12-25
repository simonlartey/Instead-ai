import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";

import type {
  CatalogPage,
  EvidencePage,
  MyBusiness,
  OffersPage,
  OpportunityPage,
  RedeemedOffer,
  ResultsPage,
  TeamPage,
} from "../api";
import { App } from "../App";
import catalog from "./catalog.json";
import evidence from "./evidence.json";
import offers from "./offers.json";
import example from "./page.json";
import results from "./results.json";
import team from "./team.json";

export const PAGE = example as OpportunityPage;
export const EVIDENCE = evidence as EvidencePage;

export const CATALOG = catalog as CatalogPage;
export const OFFERS = offers as OffersPage;
export const RESULTS = results as ResultsPage;
export const TEAM = team as TeamPage;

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

/** An error with the reason that the server gives. */
interface Refusal {
  status: number;
  reason: string;
}

/** An answer, or the status of an error. */
type Answer =
  | { businesses: MyBusiness[] }
  | CatalogPage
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

/**
 * Answer each path from `answers`, and return the list of requests.
 *
 * A path is read, unless it starts with a method, as in "PUT /x". What is
 * sent with those is added to `changes`.
 */
export function serve(
  answers: Record<string, Answer | Refusal | (() => Answer | Refusal)>,
  changes: Change[] = [],
) {
  const asked: string[] = [];
  const all: typeof answers = {
    "/me/businesses": { businesses: [NOODLE_BAR] },
    ...answers,
  };

  vi.stubGlobal("fetch", (url: string, options: RequestInit = {}) => {
    const address = url.replace("/api/v1", "");
    const { method, body } = options;
    const path = method === undefined ? address : `${method} ${address}`;
    asked.push(path);

    if (method !== undefined) {
      changes.push({
        method,
        path: address,
        body: typeof body === "string" ? JSON.parse(body) : undefined,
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
