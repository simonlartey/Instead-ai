// What waits for somebody in the business. The most urgent comes first.

import type {
  CatalogPage,
  OffersPage,
  Opportunity,
  OwnOffer,
} from "../api";
import { nameNeed, WEEK_PARTS } from "../market/needs";
import { countDays } from "../offers/describe";
import { listWords, lowerFirst } from "../words";

export interface Task {
  id: string;
  title: string;
  about: string;
  action: string;
  /** From the address of the business on. */
  path: string;
}

export function listTasks(
  needs: Opportunity[],
  catalog: CatalogPage | null,
  offers: OffersPage | null,
): Task[] {
  return [
    ...(offers?.offers ?? []).flatMap((offer) => readOffer(offer, needs)),
    ...readCatalog(catalog),
  ];
}

function readOffer(offer: OwnOffer, needs: Opportunity[]): Task[] {
  const { id, state, title, need, capacity, runs_days: days } = offer;

  if (state === "ready") {
    return [
      {
        id: `offer-${id}`,
        title: `Publish “${title}”`,
        about: `It can start now, with ${capacity} places for ${countDays(days)}.`,
        action: "Publish",
        path: `offers/${id}`,
      },
    ];
  }

  if (state !== "draft") {
    return [];
  }

  const missing = needs.find((item) => item.id === offer.opportunity_id)
    ?.people_at_least.not_found;
  const about =
    offer.review_note === null
      ? `This draft answers ${lowerFirst(nameNeed(need))} on ` +
        lowerFirst(WEEK_PARTS[need.week_part]) +
        (missing ? `, where ${missing}+ people found nothing.` : ".")
      : `Instead asked for a change: ${offer.review_note}`;

  return [
    {
      id: `offer-${id}`,
      title: `Finish “${title}”`,
      about,
      action: "Continue",
      path: `offers/${id}`,
    },
  ];
}

function readCatalog(catalog: CatalogPage | null): Task[] {
  if (catalog === null) {
    return [];
  }

  const tasks: Task[] = [];
  const names = new Map(
    [...catalog.choices.categories, ...catalog.choices.needs].map(
      ({ value, label }) => [value, label],
    ),
  );
  const items = catalog.locations.flatMap(({ offers }) => offers);
  const old = items.filter((item) => !item.is_known);
  const open = catalog.choices.needs.filter(({ value }) =>
    items.some(
      (item) =>
        item.is_known &&
        !item.needs_met.includes(value) &&
        !item.needs_not_met.includes(value),
    ),
  );

  if (items.length === 0) {
    tasks.push({
      id: "sell",
      title: "Say what you sell",
      about: "Then we can compare it with what people look for.",
      action: "Add it",
      path: "catalog",
    });
  }

  if (catalog.locations.some(({ hours }) => !hours.is_known)) {
    tasks.push({
      id: "hours",
      title: "Confirm your opening hours",
      about: "They are missing or too old, so they don’t count.",
      action: "Confirm",
      path: "catalog",
    });
  }

  if (old.length > 0) {
    tasks.push({
      id: "old",
      title: `Confirm ${listWords(
        old.map(({ category }) =>
          lowerFirst(names.get(category) ?? category),
        ),
      )}`,
      about: `You confirmed this more than ${catalog.fresh_days} days ago, so it does not count.`,
      action: "Confirm",
      path: "catalog",
    });
  }

  if (open.length > 0) {
    tasks.push({
      id: "questions",
      title:
        open.length === 1
          ? "Answer a question in your catalog"
          : `Answer ${open.length} questions in your catalog`,
      about: `We don’t know about ${nameSome(open.map(({ label }) => label))}, so it does not count.`,
      action: "Answer",
      path: "catalog",
    });
  }

  return tasks;
}

/** Two of them are enough to know what it is about. */
function nameSome(labels: string[]): string {
  const names = labels.slice(0, 2).map((label) =>
    label === "Wi-Fi" ? label : lowerFirst(label),
  );

  return labels.length > 3
    ? listWords([...names, `${labels.length - 2} more`])
    : listWords([...names, ...labels.slice(2).map((name) => lowerFirst(name))]);
}
