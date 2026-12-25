import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";

import type { EvidencePage, MyBusiness, OpportunityPage } from "../api";
import { App } from "../App";
import evidence from "./evidence.json";
import example from "./page.json";

export const PAGE = example as OpportunityPage;
export const EVIDENCE = evidence as EvidencePage;

export const NOODLE_BAR: MyBusiness = {
  id: 1,
  name: "Invented Noodle Bar",
  is_synthetic: true,
  role: "owner",
  permissions: ["see_opportunities"],
};
export const COFFEE: MyBusiness = {
  ...NOODLE_BAR,
  id: 3,
  name: "Invented Corner Coffee",
  role: "manager",
};

/** An answer, or the status of an error. */
type Answer =
  | { businesses: MyBusiness[] }
  | EvidencePage
  | OpportunityPage
  | number;

/** Answer each path from `answers`, and return the list of requests. */
export function serve(answers: Record<string, Answer | (() => Answer)>) {
  const asked: string[] = [];
  const all: typeof answers = {
    "/me/businesses": { businesses: [NOODLE_BAR] },
    ...answers,
  };

  vi.stubGlobal("fetch", (url: string) => {
    const path = url.replace("/api/v1", "");
    asked.push(path);
    const found = all[path] ?? 404;
    const answer = typeof found === "function" ? found() : found;

    return Promise.resolve(
      typeof answer === "number"
        ? new Response("{}", { status: answer })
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
