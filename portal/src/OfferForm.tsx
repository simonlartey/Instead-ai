import { type SubmitEvent, useId, useState } from "react";

import {
  addOffer,
  type Availability,
  type CatalogOffer,
  type CatalogPage,
  changeOffer,
  type OfferFacts,
} from "./api";
import { SaveProblem } from "./SaveProblem";
import { useSave } from "./useSave";
import { AVAILABILITY, readPrice, writePrice } from "./words";

interface Props {
  businessId: string;
  locationId: number;
  choices: CatalogPage["choices"];
  // Without one, this adds a new offer.
  offer?: CatalogOffer;
  cancel: () => void;
  done: (message: string) => void;
  reload: () => void;
}

export function OfferForm(props: Props) {
  const { businessId, locationId, choices, offer, cancel, done, reload } =
    props;
  // The same for each attempt, so that a lost answer adds nothing twice.
  const [requestId] = useState(() => crypto.randomUUID());
  const [isPriceWrong, setIsPriceWrong] = useState(false);
  const [save, isSaving, error] = useSave();
  const id = useId();

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const read = (name: string) => data.get(name) as string;
    const price = readPrice(read("price"));
    setIsPriceWrong(price === undefined);

    if (price === undefined) {
      (form.elements.namedItem("price") as HTMLInputElement).focus();
      return;
    }

    const needs = (answer: string) =>
      choices.needs
        .map(({ value }) => value)
        .filter((value) => read(`need ${value}`) === answer);
    const facts: OfferFacts = {
      category: read("category"),
      price_cents: price,
      needs_met: needs("yes"),
      needs_not_met: needs("no"),
      availability: read("availability") as Availability,
    };

    save(
      () =>
        offer === undefined
          ? addOffer(businessId, locationId, requestId, facts)
          : changeOffer(businessId, offer, facts),
      () => {
        done(offer === undefined ? "The offer was added." : "Saved.");
      },
    );
  }

  return (
    <form className="edit" onSubmit={submit} aria-labelledby={`${id}title`}>
      <h3 id={`${id}title`}>
        {offer === undefined ? "Add an offer" : "Change this offer"}
      </h3>
      <label>
        What is it?
        <select
          name="category"
          required
          autoFocus
          defaultValue={offer?.category ?? ""}
        >
          <option value="">Choose one</option>
          {choices.categories.map(({ value, label }) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label>
        The least that one person usually pays, in dollars
        <input
          name="price"
          inputMode="decimal"
          autoComplete="off"
          defaultValue={writePrice(offer?.price_cents ?? null)}
          aria-invalid={isPriceWrong}
          aria-describedby={`${id}price`}
        />
      </label>
      <p className={isPriceWrong ? "wrong" : "details"} id={`${id}price`}>
        {isPriceWrong
          ? "Write a price such as 12 or 12.50, up to 100000."
          : "0 means free. Leave it empty if there is no usual price."}
      </p>
      <label>
        Can people get it now?
        <select
          name="availability"
          defaultValue={offer?.availability ?? "available"}
        >
          {Object.entries(AVAILABILITY).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <fieldset>
        <legend>What does it have?</legend>
        {choices.needs.map(({ value, label }) => (
          <label key={value}>
            {label}
            <select
              name={`need ${value}`}
              defaultValue={
                offer?.needs_met.includes(value)
                  ? "yes"
                  : offer?.needs_not_met.includes(value)
                    ? "no"
                    : ""
              }
            >
              <option value="">Not known</option>
              <option value="yes">Yes</option>
              <option value="no">No</option>
            </select>
          </label>
        ))}
      </fieldset>
      <SaveProblem error={error} reload={reload} />
      <div className="actions">
        <button type="submit" className="main" disabled={isSaving}>
          {isSaving ? "Saving…" : "Save"}
        </button>
        <button type="button" onClick={cancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
