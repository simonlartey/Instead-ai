// What Flask answers. tests/test_portal.py compares the examples in
// testing/ with real answers, so that both sides stay the same.

export type Role = "owner" | "manager" | "staff";

export interface Business {
  id: number;
  name: string;
  is_synthetic: boolean;
  role: Role;
}

export interface MyBusiness extends Business {
  permissions: string[];
}

/** Who is signed in, and where they were last. */
export interface Me {
  businesses: MyBusiness[];
  // Empty if they were in none, or can't open it any more.
  last_business_id: number | null;
  account: { name: string; email: string };
}

export type TimeWindow = "morning" | "afternoon" | "evening" | "late_night";
export type WeekPart = "weekdays" | "weekend";

export interface Need {
  category: string;
  category_label: string;
  time_window: TimeWindow | null;
  time_window_label: string | null;
  week_part: WeekPart;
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

export interface Trend {
  direction: Direction;
  change_percent: number | null;
}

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
  trend: Trend;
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

/** The weekly demand of one category in the area. */
export interface CategoryDemand {
  category: string;
  category_label: string;
  // Signs of demand and not people, for each of the mondays.
  signs_at_least: AtLeast[];
  trend: Trend;
  // How many of its needs the known offers cover, and how.
  covers: Record<WeekPart, Record<Cover, number>>;
}

export interface DemandPage extends State {
  mondays: string[];
  categories: CategoryDemand[];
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

export type Availability = "available" | "unavailable" | "unknown";

/** What an owner says about an offer. Empty means not known. */
export interface OfferFacts {
  category: string;
  price_cents: number | null;
  needs_met: string[];
  needs_not_met: string[];
  availability: Availability;
}

export interface CatalogOffer extends OfferFacts {
  id: number;
  location_id: number;
  // Sent back with a change, so that it can't replace a newer one.
  version: number;
  confirmed_at: string | null;
  // Not if it is too old. It then counts as not known.
  is_known: boolean;
}

/** Times such as 09:30. An end that is not after the start is the next day. */
export interface Span {
  opens: string;
  closes: string;
}

export interface HoursFacts {
  // From Monday. An empty list means closed, and null means not known.
  week: (Span[] | null)[];
  // Days that differ from the week, from today on.
  days: { day: string; hours: Span[] }[];
}

export interface CatalogHours extends HoursFacts {
  version: number;
  confirmed_at: string | null;
  is_known: boolean;
}

export interface CatalogLocation {
  id: number;
  hours: CatalogHours;
  offers: CatalogOffer[];
}

export interface CatalogPage {
  business: Business;
  choices: {
    categories: Choice[];
    needs: Choice[];
  };
  fresh_days: number;
  // The date in the area of the business.
  today: string;
  locations: CatalogLocation[];
}

export interface Member {
  user_id: number;
  email: string;
  role: Role;
  is_you: boolean;
}

export interface TeamPage {
  business: Business;
  choices: { roles: Choice[] };
  members: Member[];
}

export type OfferState =
  | "draft"
  | "in_review"
  | "collecting"
  | "ready"
  | "published"
  | "ended"
  | "cancelled";

export type OfferAction =
  | "submit"
  | "take_back"
  | "publish"
  | "end"
  | "cancel";

/** What a business writes in an offer for a limited time. */
export interface LimitedFacts {
  location_id: number;
  title: string;
  details: string;
  // Empty if it differs.
  price_cents: number | null;
  capacity: number;
  // How many people must want it first. Empty if nobody is asked.
  interest_goal: number | null;
  runs_days: number;
}

export interface LimitedOffer extends LimitedFacts {
  id: number;
  version: number;
  state: OfferState;
  // What is possible now.
  actions: OfferAction[];
  opportunity_id: string;
  need: Need;
  // Empty below the smallest group.
  interested_at_least: number | null;
  places_taken: number;
  review_note: string | null;
  collects_until: string | null;
  published_at: string | null;
  ends_at: string | null;
}

/** The people of an offer, from the moment that it is published. */
export interface OfferPeople {
  told_at_least: AtLeast;
  claimed: number;
  came: number;
}

export interface OwnOffer extends LimitedOffer {
  // Empty if it was never published.
  people: OfferPeople | null;
}

export interface OffersPage {
  business: Business;
  location_ids: number[];
  smallest_goal: number;
  time_zone: string;
  offers: OwnOffer[];
}

export class ApiError extends Error {
  readonly status: number;
  // What the server says about a change that it refused.
  readonly reason: string | undefined;

  constructor(status: number, reason?: string) {
    super(`The server answered ${status}.`);
    this.status = status;
    this.reason = reason;
  }
}

async function load<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await ask(path, { signal: signal ?? null });

  return (await response.json()) as T;
}

async function send(method: string, path: string, body?: object) {
  await ask(path, {
    method,
    ...(body && { body: JSON.stringify(body) }),
  });
}

async function ask(path: string, options: RequestInit): Promise<Response> {
  const response = await fetch(`/api/v1${path}`, {
    ...options,
    headers: {
      Accept: "application/json",
      ...(options.body && { "Content-Type": "application/json" }),
    },
  });

  if (!response.ok) {
    throw new ApiError(response.status, await readReason(response));
  }

  return response;
}

async function readReason(response: Response): Promise<string | undefined> {
  try {
    const answer = (await response.json()) as {
      error?: { message?: string };
    };

    return answer.error?.message;
  } catch {
    // Not from Flask, for example from a proxy.
    return undefined;
  }
}

export function loadMe(signal: AbortSignal): Promise<Me> {
  return load("/me/businesses", signal);
}

/** The next sign-in starts in this business. */
export function rememberBusiness(businessId: number): Promise<void> {
  return send("PUT", "/me/workspace", { business_id: businessId });
}

function loadOpportunities(
  businessId: string,
  query: string,
  signal: AbortSignal,
): Promise<OpportunityPage> {
  return load(
    `/businesses/${encodeURIComponent(businessId)}/opportunities?${query}`,
    signal,
  );
}

/** The whole list. It is loaded in parts, as the server answers at most 50. */
export async function loadAllOpportunities(
  businessId: string,
  signal: AbortSignal,
): Promise<OpportunityPage> {
  const first = await loadOpportunities(businessId, "limit=50", signal);
  const opportunities = [...first.opportunities];
  let cursor = first.next_cursor;

  while (cursor !== null) {
    const next = await loadOpportunities(
      businessId,
      new URLSearchParams({ limit: "50", cursor }).toString(),
      signal,
    );
    opportunities.push(...next.opportunities);
    cursor = next.next_cursor;
  }

  return { ...first, opportunities, next_cursor: null };
}

export function loadDemand(
  businessId: string,
  signal: AbortSignal,
): Promise<DemandPage> {
  return load(`/businesses/${encodeURIComponent(businessId)}/demand`, signal);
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

function catalogPath(businessId: string): string {
  return `/businesses/${encodeURIComponent(businessId)}/catalog`;
}

export function loadCatalog(
  businessId: string,
  signal: AbortSignal,
): Promise<CatalogPage> {
  return load(catalogPath(businessId), signal);
}

/** Sending the same request ID again never adds a second offer. */
export function addOffer(
  businessId: string,
  locationId: number,
  requestId: string,
  facts: OfferFacts,
): Promise<void> {
  return send("POST", `${catalogPath(businessId)}/offers`, {
    ...facts,
    location_id: locationId,
    request_id: requestId,
  });
}

/** Replace an offer. The same facts again only confirm it. */
export function changeOffer(
  businessId: string,
  offer: CatalogOffer,
  facts: OfferFacts,
): Promise<void> {
  return send("PUT", `${catalogPath(businessId)}/offers/${offer.id}`, {
    ...facts,
    version: offer.version,
  });
}

export function removeOffer(
  businessId: string,
  offer: CatalogOffer,
): Promise<void> {
  return send(
    "DELETE",
    `${catalogPath(businessId)}/offers/${offer.id}?version=${offer.version}`,
  );
}

/** Replace all hours of a location. The same hours again only confirm them. */
export function changeHours(
  businessId: string,
  location: CatalogLocation,
  { week, days }: HoursFacts,
): Promise<void> {
  return send(
    "PUT",
    `${catalogPath(businessId)}/locations/${location.id}/hours`,
    { week, days, version: location.hours.version },
  );
}

function teamPath(businessId: string): string {
  return `/businesses/${encodeURIComponent(businessId)}/members`;
}

export function loadTeam(
  businessId: string,
  signal: AbortSignal,
): Promise<TeamPage> {
  return load(teamPath(businessId), signal);
}

export function addMember(
  businessId: string,
  email: string,
  role: string,
): Promise<void> {
  return send("POST", teamPath(businessId), { email, role });
}

/** The role that was seen goes along, so that no newer one is replaced. */
export function changeRole(
  businessId: string,
  member: Member,
  role: string,
): Promise<void> {
  return send("PUT", `${teamPath(businessId)}/${member.user_id}`, {
    role,
    seen_role: member.role,
  });
}

export function removeMember(
  businessId: string,
  member: Member,
): Promise<void> {
  return send(
    "DELETE",
    `${teamPath(businessId)}/${member.user_id}?seen_role=${member.role}`,
  );
}

function offersPath(businessId: string): string {
  return `/businesses/${encodeURIComponent(businessId)}/offers`;
}

export function loadOffers(
  businessId: string,
  signal: AbortSignal,
): Promise<OffersPage> {
  return load(offersPath(businessId), signal);
}

/** Sending the same request ID again never adds a second draft. */
export function addLimitedOffer(
  businessId: string,
  opportunityId: string,
  requestId: string,
  facts: LimitedFacts,
): Promise<void> {
  return send("POST", offersPath(businessId), {
    ...facts,
    opportunity_id: opportunityId,
    request_id: requestId,
  });
}

export function changeLimitedOffer(
  businessId: string,
  offer: LimitedOffer,
  facts: LimitedFacts,
): Promise<void> {
  return send("PUT", `${offersPath(businessId)}/${offer.id}`, {
    ...facts,
    version: offer.version,
  });
}

export function moveOffer(
  businessId: string,
  offer: LimitedOffer,
  action: OfferAction,
): Promise<void> {
  return send("POST", `${offersPath(businessId)}/${offer.id}/actions`, {
    action,
    version: offer.version,
  });
}

/** What the staff hand out. Nothing says who the person is. */
export interface RedeemedOffer {
  title: string;
  details: string;
  price_cents: number | null;
}

/** Sending the same request ID again never uses a second place. */
export async function redeemCode(
  businessId: string,
  code: string,
  requestId: string,
): Promise<RedeemedOffer> {
  const response = await ask(
    `/businesses/${encodeURIComponent(businessId)}/redemptions`,
    {
      method: "POST",
      body: JSON.stringify({ code, request_id: requestId }),
    },
  );

  return ((await response.json()) as { offer: RedeemedOffer }).offer;
}

/** The people of four weeks who had this need. Empty is too few. */
export interface NeedThen {
  last_day: string;
  asked_at_least: AtLeast;
  not_found_at_least: AtLeast;
  found_at_least: AtLeast;
}

export interface ResultsPage {
  business: Business;
  smallest_group: number;
  offer: LimitedOffer;
  told_at_least: AtLeast;
  claimed: number;
  came: number;
  need: {
    // Empty if nothing was counted then.
    before: NeedThen | null;
    after: NeedThen | null;
    is_too_early: boolean;
    after_ready_on: string;
  };
}

export function loadResults(
  businessId: string,
  offerId: string,
  signal: AbortSignal,
): Promise<ResultsPage> {
  return load(
    `${offersPath(businessId)}/${encodeURIComponent(offerId)}/results`,
    signal,
  );
}
