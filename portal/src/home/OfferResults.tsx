import { useCallback, useState } from "react";
import { Link } from "react-router";

import { loadResults, type OffersPage, type OwnOffer } from "../api";
import { useBusinessData } from "../BusinessData";
import { PlacesBar } from "../charts/marks";
import { describeState } from "../offers";
import { Pane } from "../ui/Pane";
import { useLoad } from "../useLoad";
import { describeAtLeast } from "../words";

const MOST_OFFERS = 3;
// The results compare the four weeks before an offer with those after it.
const COMPARED = 29 * 24 * 60 * 60 * 1000;

type Published = OwnOffer & { people: NonNullable<OwnOffer["people"]> };

/** What came of the offers that were published. */
export function OfferResults({ page }: { page: OffersPage }) {
  const { business } = useBusinessData();
  const path = `/${business.id}/offers`;
  const published = page.offers
    .filter((offer): offer is Published => offer.people !== null)
    .sort((a, b) =>
      (b.published_at ?? "").localeCompare(a.published_at ?? ""),
    );
  // An offer can only be compared once its weeks are over.
  const [now] = useState(Date.now);
  const old = published.find(
    ({ published_at: moment }) =>
      moment !== null && now - Date.parse(moment) > COMPARED,
  );

  if (published.length === 0) {
    return (
      <Pane className="offer-results" title="Your offers">
        <div className="message">
          <p className="soft">
            None is published yet. An offer answers one need, and the people
            who asked for it are told about it.
          </p>
          <Link className="button small" to={`/${business.id}/opportunities`}>
            Choose a need
          </Link>
        </div>
      </Pane>
    );
  }

  const sum = (count: (offer: Published) => number) =>
    published.reduce((total, offer) => total + count(offer), 0);
  const claimed = sum(({ people }) => people.claimed);

  return (
    <Pane
      className="offer-results"
      title="Your offers"
      action={
        <Link className="link" to={path}>
          All offers
        </Link>
      }
    >
      <div className="totals">
        <p>
          <b>{claimed}</b> of {sum(({ capacity }) => capacity)} places claimed
        </p>
        <p>
          <b>{sum(({ people }) => people.came)}</b> of {claimed} came and used
          it
        </p>
      </div>
      <ul className="offer-bars">
        {published.slice(0, MOST_OFFERS).map((offer) => (
          <li key={offer.id}>
            <Link to={`${path}/${offer.id}/results`}>
              <span className="between">
                <strong>{offer.title}</strong>
                <span className="muted">
                  {describeState(offer, page.time_zone)[0]}
                </span>
              </span>
              <PlacesBar
                places={offer.capacity}
                claimed={offer.people.claimed}
                came={offer.people.came}
              />
              <span className="between muted">
                <span className="is-claimed">
                  {offer.people.claimed} of {offer.capacity} claimed
                </span>
                <span className="is-used">{offer.people.came} used</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {old && <Afterwards offer={old} businessId={String(business.id)} />}
    </Pane>
  );
}

/** How the need changed after the newest offer that is old enough. */
function Afterwards({
  offer,
  businessId,
}: {
  offer: OwnOffer;
  businessId: string;
}) {
  const offerId = String(offer.id);
  const load = useCallback(
    (signal: AbortSignal) => loadResults(businessId, offerId, signal),
    [businessId, offerId],
  );
  const [loaded] = useLoad(load);

  // It is only one more line, so the page does without it.
  if (loaded.state !== "ready") {
    return null;
  }

  const { need, smallest_group: smallest } = loaded.value;

  if (need.before === null || need.after === null || need.is_too_early) {
    return null;
  }

  return (
    <p className="pane-foot afterwards">
      <span>
        After {offer.title}, people who found nothing went from{" "}
        <b>{describeAtLeast(need.before.not_found_at_least, smallest)}</b> to{" "}
        <b>{describeAtLeast(need.after.not_found_at_least, smallest)}</b>. Other
        things can cause this too.{" "}
        <Link className="link" to={`/${businessId}/offers/${offerId}/results`}>
          Compare
        </Link>
      </span>
    </p>
  );
}
