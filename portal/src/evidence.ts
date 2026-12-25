// Turns the evidence of the server into sentences.

import type {
  CheckedOffer,
  Doubt,
  Evidence,
  Need,
  Opportunity,
} from "./api";

const DAYS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

export const DOUBTS: Record<Doubt, string> = {
  supply_not_known:
    "Some offers could fit, but their details are missing or old.",
  few_offers: "Fewer than three offers have clear answers.",
  aging_data: "Some of the shops confirmed their details a while ago.",
  days_matter:
    "It is different on other days, and we only guess which days people mean " +
    "from the day on which they asked.",
  few_answers: "Too few people said if they found something.",
};

export const PARTS: Record<keyof Opportunity["parts"], [string, string]> = {
  demand: ["Demand", "People who asked count three times, searches once"],
  unmet: ["Not found", "Of the people who answered, how many found nothing"],
  trend: ["Trend", "50 is steady, for the whole category"],
};

function joinWords(words: string[]): string {
  return new Intl.ListFormat("en-US").format(words);
}

function nameDays(days: number[]): string {
  return joinWords(days.map((day) => DAYS[day] ?? ""));
}

/** Who asked and who found nothing. Numbers that are too small stay out. */
export function describeDemand({ people_at_least: people }: Opportunity) {
  const known = [
    [people.asked, "asked for this"],
    [people.wrote, "wrote about it"],
    [people.searched, "searched for it"],
    [people.not_found, "found nothing that fits"],
  ].filter(([count]) => count !== null);

  return `${joinWords(
    known.map(([count, did], index) =>
      index === 0
        ? `${String(count)} or more people ${String(did)}`
        : `${String(count)} or more ${String(did)}`,
    ),
  )}.`;
}

export function describeSupply({ kind, supply }: Evidence): string {
  const { offers, known_offers: known, covered_weekdays: days } = supply;

  if (kind === "partly_covered") {
    return supply.cover === "far_away"
      ? "Something fits, but only farther away."
      : `Something nearby fits, but only on ${nameDays(days)}.`;
  }

  if (kind === "likely_gap") {
    return offers === 1
      ? "The only offer we know of does not fit."
      : `None of the ${offers} offers we know of fits.`;
  }

  if (offers === 0) {
    return "We don’t know of any offer here, which does not mean there is none.";
  }

  if (known === 0) {
    return offers === 1
      ? "We know of 1 offer, but not enough to tell if it fits."
      : `We know of ${offers} offers, but not enough to tell if they fit.`;
  }

  return (
    `Of the ${offers} offers we know of, ${known} ` +
    `${known === 1 ? "does" : "do"} not fit, and we can’t tell for ` +
    `${offers - known}.`
  );
}

export function describeFit({ fits }: CheckedOffer): string {
  const days = Object.keys(fits).map(Number);
  const fitting = days.filter((day) => fits[day] === "yes");

  if (fitting.length === days.length) {
    return "Fits";
  }

  if (fitting.length > 0) {
    return `Fits on ${nameDays(fitting)}`;
  }

  return Object.values(fits).includes("unknown") ? "Not known" : "Does not fit";
}

export function describeDistance(meters: number): string {
  const miles = meters / 1609.344;

  return miles < 0.1 ? "Less than 0.1 miles" : `${miles.toFixed(1)} miles`;
}

/** Say why an offer does not fit, or what is not known about it. */
export function describeProblems(offer: CheckedOffer, need: Need): string[] {
  const reasons = new Map<string, number[]>();

  for (const [name, { answer, reason }] of Object.entries(offer.problems)) {
    const day = /^open_(\d)$/.exec(name)?.[1];
    const text =
      day === undefined
        ? describeOffer(name, answer === "no", reason, need)
        : describeHours(answer === "no", reason);
    const days = reasons.get(text) ?? [];
    reasons.set(text, day === undefined ? days : [...days, Number(day)]);
  }

  const all = Object.keys(offer.fits).length;

  return [...reasons].map(([text, days]) =>
    days.length === 0 || days.length === all
      ? text
      : `${text} on ${nameDays(days)}`,
  );
}

function describeOffer(
  name: string,
  isNo: boolean,
  reason: string,
  need: Need,
): string {
  // One sentence is enough, whatever else depends on it.
  if (!isNo && reason !== "not_given") {
    return "Details confirmed too long ago";
  }

  if (name === "available") {
    return isNo ? "Not on offer now" : "Not known if it is on offer now";
  }

  if (name === "price") {
    return isNo ? `Costs more than ${readPrice(need)}` : "Price not known";
  }

  const label = need.need_labels[need.needs.indexOf(name)] ?? name;

  return isNo ? `Does not have: ${label}` : `Not known: ${label}`;
}

function describeHours(isNo: boolean, reason: string): string {
  if (!isNo) {
    return reason === "not_given"
      ? "Opening hours not known"
      : "Opening hours confirmed too long ago";
  }

  return reason === "closed"
    ? "Closed at this time"
    : "Open for too little of this time";
}

function readPrice(need: Need): string {
  return ((need.max_price_cents ?? 0) / 100).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  });
}

/** The trend in words, with what it was compared to. */
export function describeTrend({ trend }: Opportunity): string {
  const percent = Math.abs(trend.change_percent ?? 0);

  switch (trend.direction) {
    case "up":
      return `Rising: last week was ${percent}% above the three weeks before.`;
    case "down":
      return `Falling: last week was ${percent}% below the three weeks before.`;
    case "steady":
      return "Steady: last week was close to the three weeks before.";
    case "not_enough_data":
      return (
        "Not enough data to say if it is rising or falling. That needs four " +
        "whole weeks with enough demand."
      );
  }
}
