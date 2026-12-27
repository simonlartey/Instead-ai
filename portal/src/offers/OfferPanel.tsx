import { type ReactNode, useCallback } from "react";
import { Link } from "react-router";

import {
  loadResults,
  type OffersPage,
  type OwnOffer,
  type ResultsPage,
} from "../api";
import { useBusinessData } from "../BusinessData";
import { describeTerms, nameNeed } from "../market/needs";
import { Problem } from "../Problem";
import { useLoad } from "../useLoad";
import { describeAtLeast, describeDay, describeExactPrice } from "../words";
import { Checks } from "./Checks";
import { StepBar } from "./Comparison";
import {
  countDays,
  describeInterest,
  describeState,
  isPublished,
  lastDay,
  type PublishedOffer,
} from "./describe";
import { OtherActions } from "./OfferActions";
import { Slope } from "./Slope";

interface Props {
  offer: OwnOffer;
  page: OffersPage;
}

/** One offer: its state, the way from message to counter, and its need. */
export function OfferPanel({ offer, page }: Props) {
  const { state, people, runs_days: days } = offer;
  const explanation = describeState(offer, page.time_zone)[1];

  return (
    <>
      <section className="section first">
        <h3 className="lead">{offer.title}</h3>
        <p className="muted">{offer.details}</p>
        {state === "draft" && offer.review_note !== null && (
          <p className="notice">
            <strong>Please change this first:</strong> {offer.review_note}
          </p>
        )}
        <dl className="offer-facts">
          <div>
            <dt>Price</dt>
            <dd>{describeExactPrice(offer.price_cents)}</dd>
          </div>
          <div>
            <dt>Places</dt>
            <dd>{offer.capacity}</dd>
          </div>
          <div>
            <dt>
              {offer.ends_at === null
                ? "Runs for"
                : state === "ended"
                  ? "Ended"
                  : "Ends"}
            </dt>
            <dd>
              {offer.ends_at === null
                ? countDays(days)
                : lastDay(offer.ends_at, page.time_zone)}
            </dd>
          </div>
        </dl>
        <Steps offer={offer} />
        <p className="muted">{explanation}</p>
        <OtherActions offer={offer} page={page} />
      </section>
      {isPublished(offer) ? (
        <Results offer={offer} smallest={page.smallest_goal} />
      ) : (
        people === null &&
        offer.interest_goal !== null &&
        state !== "draft" && (
          <section className="section">
            <h2>Interest</h2>
            <p>
              {describeInterest(offer, page.smallest_goal)} want it. It needs{" "}
              {offer.interest_goal}.
            </p>
          </section>
        )
      )}
      <AnsweredNeed offer={offer} />
      {(state === "draft" || state === "ready") && (
        <section className="section">
          <h2>Does it fit?</h2>
          <Checks
            need={offer.need}
            opportunityId={offer.opportunity_id}
            price={offer.price_cents}
            places={offer.capacity}
          />
        </section>
      )}
    </>
  );
}

function Steps({ offer: { state } }: { offer: OwnOffer }) {
  if (state === "cancelled") {
    return null;
  }

  const waiting =
    state === "in_review"
      ? "In review"
      : state === "collecting"
        ? "Interest"
        : "Ready";
  const now = { draft: 0, published: 2, ended: 3 }[state as string] ?? 1;

  return (
    <ol className="steps">
      {["Draft", waiting, "Live", "Ended"].map((name, index) => (
        <li
          key={name}
          className={index < now ? "is-done" : undefined}
          aria-current={index === now ? "step" : undefined}
        >
          {name}
        </li>
      ))}
    </ol>
  );
}

function Results({
  offer,
  smallest,
}: {
  offer: PublishedOffer;
  smallest: number;
}) {
  const { business } = useBusinessData();
  const businessId = String(business.id);
  const offerId = String(offer.id);
  const load = useCallback(
    (signal: AbortSignal) => loadResults(businessId, offerId, signal),
    [businessId, offerId],
  );
  const [loaded, retry] = useLoad(load);
  const { told_at_least: told, claimed, came } = offer.people;
  const most = Math.max(told ?? 0, offer.capacity, claimed);

  return (
    <>
      <section className="section">
        <h2>From the message to the counter</h2>
        <dl className="way">
          <WayStep name="Told in Instead" kind="told" share={(told ?? 0) / most}>
            {describeAtLeast(told, smallest)}
          </WayStep>
          <WayStep
            name="Claimed a place"
            kind="claimed"
            share={claimed / most}
            rest={`of ${offer.capacity} places`}
          >
            {claimed}
          </WayStep>
          <WayStep
            name="Came and used it"
            kind="used"
            share={came / most}
            rest={`of ${claimed} who claimed`}
          >
            {came}
          </WayStep>
        </dl>
        <p className="caption muted">
          We count only people who still have messages on. People can also find
          the offer without a message.
        </p>
      </section>
      <section className="section">
        <h2>The need before and after</h2>
        {loaded.state === "loading" && (
          <p className="muted" role="status">
            Loading the weeks around it…
          </p>
        )}
        {loaded.state === "failed" && (
          <Problem error={loaded.error} retry={retry} />
        )}
        {loaded.state === "ready" && <BeforeAfter page={loaded.value} />}
      </section>
    </>
  );
}

interface WayProps {
  name: string;
  kind: string;
  share: number;
  rest?: string;
  children: ReactNode;
}

function WayStep({ name, kind, share, rest, children }: WayProps) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>
        <b>{children}</b> {rest && <span className="muted">{rest}</span>}
      </dd>
      <dd>
        <StepBar name={kind} share={share} />
      </dd>
    </div>
  );
}

function BeforeAfter({ page }: { page: ResultsPage }) {
  const { need, smallest_group: smallest } = page;
  const { before, after } = need;

  if (need.is_too_early) {
    return (
      <p className="muted">
        The four weeks after the start are not over. You can compare them from{" "}
        {describeDay(need.after_ready_on)} on.
      </p>
    );
  }

  if (before === null || after === null) {
    return (
      <p className="muted">
        {before === null && after === null
          ? "Nothing was counted in the weeks before or after it."
          : `Nothing was counted in the weeks ${
              before === null ? "before" : "after"
            } it, so there is nothing to compare.`}
      </p>
    );
  }

  return (
    <>
      <Slope before={before} after={after} smallest={smallest} />
      <p className="caption muted">
        <strong>This is no proof.</strong> A holiday, the weather or another
        shop can change these numbers too, and people answer only if they want
        to.
      </p>
    </>
  );
}

function AnsweredNeed({ offer }: { offer: OwnOffer }) {
  const { business, needs } = useBusinessData();
  const { need } = offer;
  const found = needs.opportunities.find(
    ({ id }) => id === offer.opportunity_id,
  );

  return (
    <section className="section">
      <h2>The need it answers</h2>
      <div className="between">
        <div>
          {found ? (
            <Link
              className="link"
              to={`/${business.id}/opportunities/${found.id}`}
            >
              {nameNeed(need)}
            </Link>
          ) : (
            <strong>{nameNeed(need)}</strong>
          )}
          <p className="muted">{describeTerms(need)}</p>
        </div>
        {found && (
          <p className="missing-count">
            <b>
              {describeAtLeast(
                found.people_at_least.not_found,
                needs.community.minimum_group_size,
              )}
            </b>
            <span className="muted">found nothing</span>
          </p>
        )}
      </div>
      {!found && (
        <p className="caption muted">
          It is not on the list of unmet needs any more.
        </p>
      )}
    </section>
  );
}
