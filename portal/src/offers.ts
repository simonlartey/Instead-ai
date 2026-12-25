import type { LimitedOffer, Need, OfferAction } from "./api";
import { describeMoment, describePeople } from "./words";

interface ActionWords {
  name: string;
  ask: (offer: LimitedOffer, isInvented: boolean) => string;
  confirm: string;
  done: string;
}

export const ACTIONS: Record<OfferAction, ActionWords> = {
  submit: {
    name: "Finish this draft",
    ask: (offer, isInvented) =>
      "Is the text final? You can’t change it after this. " +
      (isInvented ? "" : "Somebody from Instead reads it before people do. ") +
      (offer.interest_goal === null
        ? "Then you can publish it."
        : `It then waits until ${offer.interest_goal} people want it.`),
    confirm: "Yes, it is final",
    done: "The draft is finished.",
  },
  take_back: {
    name: "Take it back",
    ask: () => "Take it back to change it? It has to be read again then.",
    confirm: "Yes, take it back",
    done: "It is a draft again.",
  },
  publish: {
    name: "Publish",
    ask: (offer) =>
      `Publish it now? It runs for ${countDays(offer.runs_days)}, with today. ` +
      "You can end it earlier, but not change it.",
    confirm: "Yes, publish it",
    done: "The offer is published.",
  },
  end: {
    name: "End it now",
    ask: () => "End it now? Nobody new can get it, and you can’t undo this.",
    confirm: "Yes, end it",
    done: "The offer has ended.",
  },
  cancel: {
    name: "Cancel this offer",
    ask: () => "Cancel this offer? You can’t undo this.",
    confirm: "Yes, cancel it",
    done: "The offer was cancelled.",
  },
};

/** Return the state, and what it means now. */
export function describeState(
  offer: LimitedOffer,
  timeZone: string,
): [string, string] {
  switch (offer.state) {
    case "draft":
      return ["Draft", "Only your team sees it."];
    case "in_review":
      return ["In review", "Somebody from Instead reads it first."];
    case "collecting":
      return [
        "Waiting for interest",
        `It needs ${offer.interest_goal ?? 0} people who want it, by ` +
          `${lastDay(offer.collects_until, timeZone)}.`,
      ];
    case "ready":
      return ["Ready", "You can publish it."];
    case "published":
      return ["Published", `It runs until ${lastDay(offer.ends_at, timeZone)}.`];
    case "ended":
      return ["Ended", "Nobody new can get it."];
    case "cancelled":
      return ["Cancelled", "It was never published."];
  }
}

/** People can say yes from the moment that the offer is final. */
export function describeInterest(
  offer: LimitedOffer,
  smallestGroup: number,
): string {
  return offer.interested_at_least === null
    ? `Fewer than ${smallestGroup} people`
    : describePeople(offer.interested_at_least);
}

/** Before it is published, nobody can take one. */
export function describePlaces(offer: LimitedOffer): string {
  return offer.published_at === null
    ? String(offer.capacity)
    : `${offer.places_taken} of ${offer.capacity} taken`;
}

/** A title to start with. The owner can change it. */
export function suggestTitle(need: Need): string {
  return need.price_label === null
    ? need.category_label
    : `${need.category_label}, ${need.price_label.toLowerCase()}`;
}

export function countDays(days: number): string {
  return days === 1 ? "1 day" : `${days} days`;
}

/** An offer ends at midnight in its town, so its last day is the one before. */
function lastDay(moment: string | null, timeZone: string): string {
  return describeMoment(
    moment && new Date(Date.parse(moment) - 1).toISOString(),
    timeZone,
  );
}
