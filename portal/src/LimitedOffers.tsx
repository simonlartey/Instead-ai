import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useParams } from "react-router";

import {
  type LimitedOffer,
  loadOffers,
  moveOffer,
  type OfferAction,
  type OffersPage,
} from "./api";
import { LimitedOfferForm } from "./LimitedOfferForm";
import {
  ACTIONS,
  countDays,
  describeInterest,
  describePlaces,
  describeState,
} from "./offers";
import { Problem } from "./Problem";
import { SaveProblem } from "./SaveProblem";
import { useLoad } from "./useLoad";
import { useSave } from "./useSave";
import { describeDetails, describeExactPrice } from "./words";

export function LimitedOffers() {
  const { businessId = "" } = useParams();

  // The key makes sure that nothing stays from another business.
  return <OffersOf key={businessId} businessId={businessId} />;
}

function OffersOf({ businessId }: { businessId: string }) {
  const load = useCallback(
    (signal: AbortSignal) => loadOffers(businessId, signal),
    [businessId],
  );
  const [loaded, reload] = useLoad(load);
  const isNew: unknown = useLocation().state;
  const [message, setMessage] = useState({
    text: isNew === "saved" ? "The draft was saved." : "",
  });
  const status = useRef<HTMLParagraphElement>(null);

  // The button that was used is gone, so a keyboard goes on from here.
  useEffect(() => {
    if (message.text !== "") {
      status.current?.focus();
    }
  }, [message]);

  if (loaded.state === "failed") {
    return <Problem error={loaded.error} retry={reload} />;
  }

  const page = loaded.state === "loading" ? loaded.last : loaded.value;

  if (page === undefined) {
    return <p role="status">Loading your offers…</p>;
  }

  return (
    <>
      <title>Limited offers | Instead for business</title>
      <h1>Limited offers of {page.business.name}</h1>
      <p>
        An offer for a limited time and number of people, for something that
        they can’t find here. To write one, open a need in{" "}
        <Link to={`/${businessId}/opportunities`}>What people can’t find</Link>.
      </p>
      <p role="status" tabIndex={-1} ref={status} className="saved">
        {message.text}
      </p>
      {page.offers.length === 0 && <p>You have no offers yet.</p>}
      <ul className="offers">
        {page.offers.map((offer) => (
          // A newer version starts again, without an old question or error.
          <li key={`${offer.id} ${offer.version} ${offer.state}`}>
            <Offer
              businessId={businessId}
              page={page}
              offer={offer}
              reload={reload}
              done={(text) => {
                setMessage({ text });
                reload();
              }}
            />
          </li>
        ))}
      </ul>
    </>
  );
}

interface OfferProps {
  businessId: string;
  page: OffersPage;
  offer: LimitedOffer;
  done: (message: string) => void;
  reload: () => void;
}

function Offer({ businessId, page, offer, done, reload }: OfferProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [asked, setAsked] = useState<OfferAction | null>(null);
  const [save, isSaving, error] = useSave();
  const [state, explanation] = describeState(offer, page.time_zone);

  if (isOpen) {
    return (
      <LimitedOfferForm
        businessId={businessId}
        page={page}
        opportunityId={offer.opportunity_id}
        need={offer.need}
        offer={offer}
        cancel={() => {
          setIsOpen(false);
        }}
        reload={() => {
          setIsOpen(false);
          reload();
        }}
        done={() => {
          setIsOpen(false);
          done("The draft was saved.");
        }}
      />
    );
  }

  const facts = [
    ["State", `${state}. ${explanation}`],
    ["For", `${offer.need.category_label}. ${describeDetails(offer.need)}`],
    ["Price", describeExactPrice(offer.price_cents)],
    ["Places", describePlaces(offer)],
    ["Runs for", countDays(offer.runs_days)],
    ...(offer.interest_goal === null
      ? []
      : [["Want it", describeInterest(offer, page.smallest_goal)]]),
  ];

  return (
    <article aria-label={offer.title}>
      <h2>{offer.title}</h2>
      <p>{offer.details}</p>
      {offer.state === "draft" && offer.review_note !== null && (
        <p className="old">
          <strong>Please change this first:</strong> {offer.review_note}
        </p>
      )}
      <dl>
        {facts.map(([term, value]) => (
          <div key={term}>
            <dt>{term}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <SaveProblem error={error} reload={reload} />
      <div className="actions">
        {asked !== null ? (
          <>
            <p>{ACTIONS[asked].ask(offer, page.business.is_synthetic)}</p>
            <button
              type="button"
              className="main"
              disabled={isSaving}
              onClick={() => {
                save(
                  () => moveOffer(businessId, offer, asked),
                  () => {
                    done(ACTIONS[asked].done);
                  },
                );
              }}
            >
              {ACTIONS[asked].confirm}
            </button>
            <button
              type="button"
              autoFocus
              onClick={() => {
                setAsked(null);
              }}
            >
              Not now
            </button>
          </>
        ) : (
          <>
            {offer.state === "draft" && (
              <button
                type="button"
                onClick={() => {
                  setIsOpen(true);
                }}
              >
                Change
              </button>
            )}
            {offer.published_at !== null && (
              <Link to={`/${businessId}/offers/${offer.id}/results`}>
                See what came of it
              </Link>
            )}
            {offer.actions.map((action) => (
              <button
                key={action}
                type="button"
                onClick={() => {
                  setAsked(action);
                }}
              >
                {ACTIONS[action].name}
              </button>
            ))}
          </>
        )}
      </div>
    </article>
  );
}
