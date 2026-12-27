import { useState } from "react";
import { Link, useParams } from "react-router";

import type { OffersPage, OwnOffer } from "../api";
import { useBusinessData } from "../BusinessData";
import { PlacesBar } from "../charts/marks";
import { nameNeed } from "../market/needs";
import { NotFound } from "../NotFound";
import { Page } from "../ui/Page";
import { Pane } from "../ui/Pane";
import { useIsNarrow } from "../ui/useMedia";
import { describeExactPrice } from "../words";
import { Comparison } from "./Comparison";
import {
  countDays,
  countPlaces,
  describeEnd,
  describeState,
  isPublished,
} from "./describe";
import { MainAction } from "./OfferActions";
import { OfferPanel } from "./OfferPanel";

const GROUPS: { name: string; states: OwnOffer["state"][] }[] = [
  { name: "Live", states: ["published"] },
  { name: "Your turn", states: ["ready", "draft"] },
  { name: "Waiting", states: ["collecting", "in_review"] },
  { name: "Over", states: ["ended", "cancelled"] },
];

/** All offers of the business, and what came of each. */
export function Offers() {
  const { offerId } = useParams();
  const { business, offers: page } = useBusinessData();
  const isBeside = !useIsNarrow();
  const path = `/${business.id}/offers`;
  const add = (
    <Link className="button small aside" to={`${path}/new`}>
      New offer
    </Link>
  );

  if (page === null) {
    return <NotFound />;
  }

  const groups = GROUPS.map(({ name, states }) => ({
    name,
    offers: page.offers.filter(({ state }) => states.includes(state)),
  })).filter(({ offers }) => offers.length > 0);
  // The first one is beside the list until somebody chooses.
  const shown =
    offerId === undefined
      ? groups[0]?.offers[0]
      : page.offers.find(({ id }) => String(id) === offerId);

  if (offerId !== undefined && shown === undefined) {
    return <NotFound />;
  }

  if (shown === undefined) {
    return (
      <Page title="Offers">
        <Pane className="narrow">
          <div className="message">
            <h2>You have no offers yet</h2>
            <p className="soft">
              An offer is for a limited time and number of people. It answers
              one need, and the people who asked for it are told about it.
            </p>
            <Link
              className="button primary"
              to={`${path}/new`}
            >
              Choose a need
            </Link>
          </div>
        </Pane>
      </Page>
    );
  }

  const published = page.offers.filter(isPublished);

  return (
    <Page
      title="Offers"
      top={add}
      details={{
        title: describeState(shown, page.time_zone)[0],
        // A newer version starts again, without an old question or error.
        action: <MainAction key={keyOf(shown)} offer={shown} page={page} />,
        children: <OfferPanel key={keyOf(shown)} offer={shown} page={page} />,
        isOpen: offerId !== undefined,
        back: { to: path, label: "Offers" },
      }}
    >
      {published.length > 0 && (
        <Comparison
          offers={published}
          smallest={page.smallest_goal}
          path={path}
        />
      )}
      <section className="pane" aria-label="All offers">
        {groups.map(({ name, offers }) => (
          <Group
            key={name}
            name={name}
            offers={offers}
            page={page}
            path={path}
            shown={isBeside ? shown : undefined}
          />
        ))}
      </section>
    </Page>
  );
}

function keyOf({ id, version, state }: OwnOffer): string {
  return `${id} ${version} ${state}`;
}

interface GroupProps {
  name: string;
  offers: OwnOffer[];
  page: OffersPage;
  path: string;
  shown: OwnOffer | undefined;
}

const MOST_OFFERS = 6;

function Group({ name, offers, page, path, shown }: GroupProps) {
  const [isWhole, setIsWhole] = useState(false);
  const listed = isWhole ? offers : offers.slice(0, MOST_OFFERS);

  return (
    <>
      <h2 className="group-name">
        {name} <span>{offers.length}</span>
      </h2>
      <ul>
        {listed.map((offer) => (
          <li key={offer.id}>
            <Link
              className="offer-row row"
              to={`${path}/${offer.id}`}
              aria-current={offer.id === shown?.id || undefined}
            >
              <span>
                <strong>{offer.title}</strong>{" "}
                <span className="muted">{nameNeed(offer.need)}</span>
              </span>
              <b className="price">{describeExactPrice(offer.price_cents)}</b>
              <Progress offer={offer} smallest={page.smallest_goal} />
              <When offer={offer} timeZone={page.time_zone} />
            </Link>
          </li>
        ))}
      </ul>
      {listed.length < offers.length && (
        <p className="row more">
          <button
            type="button"
            className="link"
            onClick={() => {
              setIsWhole(true);
            }}
          >
            Show all {offers.length}
          </button>
        </p>
      )}
    </>
  );
}

function Progress({ offer, smallest }: { offer: OwnOffer; smallest: number }) {
  const { state, people, capacity, interest_goal: goal } = offer;

  if (people !== null) {
    return (
      <span>
        <PlacesBar
          places={capacity}
          claimed={people.claimed}
          came={people.came}
        />
        <span className="between muted">
          <span className="is-claimed">
            {people.claimed} of {capacity}
            <span className="sr-only"> claimed</span>
          </span>
          <span className="is-used">{people.came} used</span>
        </span>
      </span>
    );
  }

  return (
    <span className="soft">
      {state === "collecting" && goal !== null
        ? `Needs ${goal} people, ` +
          (offer.interested_at_least === null
            ? `fewer than ${smallest} so far`
            : `${offer.interested_at_least}+ so far`)
        : countPlaces(capacity)}
    </span>
  );
}

function When({ offer, timeZone }: { offer: OwnOffer; timeZone: string }) {
  const { state, runs_days: days } = offer;
  const end = describeEnd(offer, timeZone);

  return (
    <span className="when">
      {(state === "draft" || state === "ready" || state === "in_review") && (
        <span className={state === "ready" ? "gold" : "soft"}>
          {describeState(offer, timeZone)[0]}
        </span>
      )}
      <span className="muted">{end ?? `Runs for ${countDays(days)}`}</span>
    </span>
  );
}
