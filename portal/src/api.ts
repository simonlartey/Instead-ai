// What Flask answers. tests/test_portal_contract.py compares the example
// in testing/ with a real answer, so that both sides stay the same.

export interface Business {
  id: number;
  name: string;
  is_synthetic: boolean;
  role: "owner" | "manager" | "staff";
}

export interface MyBusiness extends Business {
  permissions: string[];
}

export interface Need {
  category: string;
  category_label: string;
  time_window: string | null;
  time_window_label: string | null;
  week_part: "weekdays" | "weekend";
  max_price_cents: number | null;
  price_label: string | null;
  needs: string[];
  need_labels: string[];
}

export type Kind = "likely_gap" | "partly_covered" | "said_no";
export type Cover = "full" | "some_days" | "far_away" | "none" | "unknown";
export type Level = "high" | "medium" | "low";
export type Direction = "up" | "down" | "steady" | "not_enough_data";
export type Doubt =
  | "supply_not_known"
  | "few_offers"
  | "aging_data"
  | "days_matter"
  | "few_answers";

// Empty means fewer people than the smallest group, or nobody.
export type AtLeast = number | null;

export interface Opportunity {
  id: string;
  kind: Kind;
  cover: Cover;
  need: Need;
  score: number;
  parts: { demand: number; unmet: number | null; trend: number | null };
  sureness: Level;
  doubts: Doubt[];
  people_at_least: {
    asked: AtLeast;
    wrote: AtLeast;
    searched: AtLeast;
    found: AtLeast;
    not_found: AtLeast;
  };
  trend: { direction: Direction; change_percent: number | null };
}

export type Answer = "yes" | "no" | "unknown";

export interface Problem {
  answer: Answer;
  reason: string;
}

export interface CheckedOffer {
  // Empty if the offer is gone since then.
  business: string | null;
  is_yours: boolean;
  confirmed_on: string | null;
  distance_meters: number;
  // By weekday, from "0" for Monday.
  fits: Record<string, Answer>;
  problems: Record<string, Problem>;
}

export interface Week {
  monday: string;
  signs_at_least: AtLeast;
}

type Part = keyof Opportunity["parts"];

export interface Evidence extends Opportunity {
  score_version: number;
  weights: Record<Part, number>;
  supply: {
    cover: Cover;
    covered_weekdays: number[];
    unknown_weekdays: number[];
    offers: number;
    known_offers: number;
    checked: CheckedOffer[];
  };
  weeks: Week[];
  related_groups: { text: string; people_at_least: number }[];
}

export interface EvidencePage extends State {
  opportunity: Evidence;
}

export interface State {
  business: Business;
  community: {
    name: string;
    is_synthetic: boolean;
    minimum_group_size: number;
  };
  status: "ok" | "not_enough_data";
  last_day: string | null;
  is_old: boolean;
}

export interface Choice {
  value: string;
  label: string;
}

export interface OpportunityPage extends State {
  choices: {
    categories: Choice[];
    time_windows: Choice[];
  };
  total: number;
  opportunities: Opportunity[];
  next_cursor: string | null;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number) {
    super(`The server answered ${status}.`);
    this.status = status;
  }
}

async function load<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    signal: signal ?? null,
    headers: { Accept: "application/json" },
  });

  if (!response.ok) {
    throw new ApiError(response.status);
  }

  return (await response.json()) as T;
}

export async function loadBusinesses(
  signal: AbortSignal,
): Promise<MyBusiness[]> {
  const answer = await load<{ businesses: MyBusiness[] }>(
    "/me/businesses",
    signal,
  );

  return answer.businesses;
}

export function loadOpportunities(
  businessId: string,
  query: string,
  signal?: AbortSignal,
): Promise<OpportunityPage> {
  const path = `/businesses/${encodeURIComponent(businessId)}/opportunities`;

  return load(query === "" ? path : `${path}?${query}`, signal);
}

export function loadEvidence(
  businessId: string,
  opportunityId: string,
  signal: AbortSignal,
): Promise<EvidencePage> {
  return load(
    `/businesses/${encodeURIComponent(businessId)}/opportunities/` +
      encodeURIComponent(opportunityId),
    signal,
  );
}
