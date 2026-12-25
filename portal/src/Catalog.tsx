import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "react-router";

import {
  type CatalogLocation,
  type CatalogOffer,
  type CatalogPage,
  changeOffer,
  loadCatalog,
  removeOffer,
} from "./api";
import { Hours } from "./Hours";
import { OfferForm } from "./OfferForm";
import { Problem } from "./Problem";
import { SaveProblem } from "./SaveProblem";
import { useLoad } from "./useLoad";
import { useSave } from "./useSave";
import { AVAILABILITY, describeMoment, describePrice } from "./words";

export function Catalog() {
  const { businessId = "" } = useParams();

  // The key makes sure that nothing stays from another business.
  return <CatalogOf key={businessId} businessId={businessId} />;
}

function CatalogOf({ businessId }: { businessId: string }) {
  const load = useCallback(
    (signal: AbortSignal) => loadCatalog(businessId, signal),
    [businessId],
  );
  const [loaded, reload] = useLoad(load);
  const [message, setMessage] = useState({ text: "" });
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
    return <p role="status">Loading what you offer…</p>;
  }

  function finish(text: string) {
    setMessage({ text });
    reload();
  }

  return (
    <>
      <title>What you offer | Instead for business</title>
      <h1>What {page.business.name} offers</h1>
      <p>
        Each day, this is compared with what people look for. What you leave
        open counts as “not known”, and never as “no”. After {page.fresh_days}{" "}
        days, please confirm it again.
      </p>
      <p role="status" tabIndex={-1} ref={status} className="saved">
        {message.text}
      </p>
      {page.locations.length === 0 && (
        <p>
          This business has no address yet. The people who run Instead can add
          it.
        </p>
      )}
      {page.locations.map((location, index) => (
        <section key={location.id}>
          <h2>
            {page.locations.length === 1
              ? "Offers"
              : `Offers at location ${index + 1}`}
          </h2>
          <Offers
            businessId={businessId}
            location={location}
            page={page}
            finish={finish}
            reload={reload}
          />
          <h2>
            {page.locations.length === 1
              ? "Opening hours"
              : `Opening hours of location ${index + 1}`}
          </h2>
          <Hours
            // A newer version starts again, without an old error.
            key={location.hours.version}
            businessId={businessId}
            location={location}
            today={page.today}
            finish={finish}
            reload={reload}
          />
        </section>
      ))}
    </>
  );
}

interface OffersProps {
  businessId: string;
  location: CatalogLocation;
  page: CatalogPage;
  finish: (message: string) => void;
  reload: () => void;
}

function Offers(props: OffersProps) {
  const { businessId, location, page, finish, reload } = props;
  // The ID of the offer that is open, or "new".
  const [open, setOpen] = useState<number | "new" | null>(null);

  function close() {
    setOpen(null);
  }

  const form = {
    businessId,
    locationId: location.id,
    choices: page.choices,
    cancel: close,
    reload: () => {
      close();
      reload();
    },
    done: (message: string) => {
      close();
      finish(message);
    },
  };

  return (
    <>
      {location.offers.length === 0 && (
        <p>
          Nothing is known about what you offer here, so your business is not
          counted yet.
        </p>
      )}
      <ul className="offers">
        {location.offers.map((offer) => (
          // A newer version starts again, without an old question or error.
          <li key={`${offer.id} ${offer.version}`}>
            {open === offer.id ? (
              <OfferForm {...form} offer={offer} />
            ) : (
              <Offer
                {...form}
                offer={offer}
                edit={() => {
                  setOpen(offer.id);
                }}
              />
            )}
          </li>
        ))}
        {open === "new" && (
          <li>
            <OfferForm {...form} />
          </li>
        )}
      </ul>
      {open !== "new" && (
        <button
          type="button"
          onClick={() => {
            setOpen("new");
          }}
        >
          Add an offer
        </button>
      )}
    </>
  );
}

interface OfferProps {
  businessId: string;
  choices: CatalogPage["choices"];
  offer: CatalogOffer;
  edit: () => void;
  done: (message: string) => void;
  reload: () => void;
}

function Offer(props: OfferProps) {
  const { businessId, choices, offer, edit, done, reload } = props;
  const [isAsking, setIsAsking] = useState(false);
  const [save, isSaving, error] = useSave();
  const name =
    choices.categories.find(({ value }) => value === offer.category)?.label ??
    offer.category;

  function list(needs: string[]): string {
    return choices.needs
      .filter(({ value }) => needs.includes(value))
      .map(({ label }) => label)
      .join(", ");
  }

  const facts = [
    ["Price", describePrice(offer.price_cents)],
    ["On offer", AVAILABILITY[offer.availability]],
    ["Has", list(offer.needs_met)],
    ["Does not have", list(offer.needs_not_met)],
    ["Confirmed", describeMoment(offer.confirmed_at)],
  ].filter(([, value]) => value !== "");

  return (
    <article aria-label={name}>
      <h3>{name}</h3>
      {!offer.is_known && (
        <p className="old">
          <strong>This is too old to count.</strong> Is it still right?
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
        {isAsking ? (
          <>
            <p>Remove this offer? You can’t undo this.</p>
            <button
              type="button"
              disabled={isSaving}
              onClick={() => {
                save(
                  () => removeOffer(businessId, offer),
                  () => {
                    done(`Removed: ${name}.`);
                  },
                );
              }}
            >
              Remove it
            </button>
            <button
              type="button"
              autoFocus
              onClick={() => {
                setIsAsking(false);
              }}
            >
              Keep it
            </button>
          </>
        ) : (
          <>
            {!offer.is_known && (
              <button
                type="button"
                disabled={isSaving}
                onClick={() => {
                  save(
                    () => changeOffer(businessId, offer, offer),
                    () => {
                      done(`Confirmed: ${name}.`);
                    },
                  );
                }}
              >
                Yes, still right
              </button>
            )}
            <button type="button" onClick={edit}>
              Change
            </button>
            <button
              type="button"
              onClick={() => {
                setIsAsking(true);
              }}
            >
              Remove
            </button>
          </>
        )}
      </div>
    </article>
  );
}
