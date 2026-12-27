import { type SubmitEvent, useId, useState } from "react";

import {
  addLimitedOffer,
  changeLimitedOffer,
  type LimitedOffer,
  type Need,
  type OffersPage,
} from "./api";
import { countDays, suggestTitle } from "./offers/describe";
import { SaveProblem } from "./SaveProblem";
import { useSave } from "./useSave";
import {
  describeDetails,
  describeExactPrice,
  readPrice,
  writePrice,
} from "./words";

interface Props {
  businessId: string;
  page: OffersPage;
  opportunityId: string;
  need: Need;
  // Without one, this writes a new draft.
  offer?: LimitedOffer;
  cancel: () => void;
  done: () => void;
  reload: () => void;
}

export function LimitedOfferForm(props: Props) {
  const { businessId, page, opportunityId, need, offer } = props;
  const { cancel, done, reload } = props;
  // The same for each attempt, so that a lost answer adds nothing twice.
  const [requestId] = useState(() => crypto.randomUUID());
  const [title, setTitle] = useState(offer?.title ?? suggestTitle(need));
  const [details, setDetails] = useState(offer?.details ?? "");
  const [price, setPrice] = useState(
    writePrice(offer ? offer.price_cents : need.max_price_cents),
  );
  const [capacity, setCapacity] = useState(String(offer?.capacity ?? 20));
  const [days, setDays] = useState(String(offer?.runs_days ?? 14));
  const [isPriceWrong, setIsPriceWrong] = useState(false);
  const [save, isSaving, error] = useSave();
  const id = useId();
  const cents = readPrice(price);

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const goal = data.get("goal") as string;
    setIsPriceWrong(cents === undefined);

    if (cents === undefined) {
      (form.elements.namedItem("price") as HTMLInputElement).focus();
      return;
    }

    const facts = {
      location_id: Number(data.get("location")),
      title,
      details,
      price_cents: cents,
      capacity: Number(capacity),
      interest_goal: goal === "" ? null : Number(goal),
      runs_days: Number(days),
    };

    save(
      () =>
        offer === undefined
          ? addLimitedOffer(businessId, opportunityId, requestId, facts)
          : changeLimitedOffer(businessId, offer, facts),
      done,
    );
  }

  return (
    <form className="edit" onSubmit={submit} aria-label="Write an offer">
      <p>
        <strong>What people look for:</strong> {need.category_label}.{" "}
        {describeDetails(need)}.
      </p>
      <label>
        Title
        <input
          required
          maxLength={80}
          autoComplete="off"
          value={title}
          onChange={(event) => {
            setTitle(event.target.value);
          }}
        />
      </label>
      <label>
        What do people get?
        <textarea
          required
          rows={4}
          maxLength={600}
          value={details}
          onChange={(event) => {
            setDetails(event.target.value);
          }}
        />
      </label>
      {page.location_ids.length > 1 ? (
        <label>
          Where?
          <select
            name="location"
            defaultValue={offer?.location_id ?? page.location_ids[0]}
          >
            {page.location_ids.map((location, index) => (
              <option key={location} value={location}>
                Location {index + 1}
              </option>
            ))}
          </select>
        </label>
      ) : (
        <input type="hidden" name="location" value={page.location_ids[0]} />
      )}
      <label>
        What one person pays you, in dollars
        <input
          name="price"
          inputMode="decimal"
          autoComplete="off"
          value={price}
          onChange={(event) => {
            setPrice(event.target.value);
          }}
          aria-invalid={isPriceWrong}
          aria-describedby={`${id}price`}
        />
      </label>
      <p className={isPriceWrong ? "wrong" : "details"} id={`${id}price`}>
        {isPriceWrong
          ? "Write a price such as 12 or 12.50, up to 100000."
          : "0 means free. Leave it empty if it differs. Nobody pays in the app."}
      </p>
      <label>
        For how many people?
        <input
          type="number"
          required
          min={1}
          max={1000}
          value={capacity}
          onChange={(event) => {
            setCapacity(event.target.value);
          }}
        />
      </label>
      <label>
        For how many days, from the day you publish it?
        <input
          type="number"
          required
          min={1}
          max={60}
          value={days}
          onChange={(event) => {
            setDays(event.target.value);
          }}
        />
      </label>
      <label>
        How many people must want it first?
        <input
          name="goal"
          type="number"
          min={page.smallest_goal}
          max={1000}
          defaultValue={offer?.interest_goal ?? ""}
          aria-describedby={`${id}goal`}
        />
      </label>
      <p className="details" id={`${id}goal`}>
        Leave it empty to publish without waiting. Otherwise at least{" "}
        {page.smallest_goal}, so that nobody can be guessed.
      </p>
      <section className="preview" aria-label="What people will see">
        <p className="details">What people will see</p>
        <h2>{title || "Your title"}</h2>
        <p>{details || "What people get."}</p>
        <p>
          {[
            page.business.name,
            describeExactPrice(cents ?? null),
            `${capacity || "?"} places`,
            countDays(Number(days)),
          ].join(" · ")}
        </p>
      </section>
      <SaveProblem error={error} reload={reload} />
      <div className="actions">
        <button type="submit" className="main" disabled={isSaving}>
          {isSaving ? "Saving…" : "Save the draft"}
        </button>
        <button type="button" onClick={cancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
