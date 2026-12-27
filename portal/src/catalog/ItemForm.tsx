import { type SubmitEvent, useState } from "react";
import { Link } from "react-router";

import {
  addOffer,
  type Availability,
  type CatalogOffer,
  type CatalogPage,
  changeOffer,
  type OfferFacts,
  removeOffer,
} from "../api";
import { useBusinessData } from "../BusinessData";
import { countMissing, nameTime } from "../market/needs";
import { SaveProblem } from "../SaveProblem";
import { Field } from "../ui/Field";
import { Question } from "../ui/Question";
import { useSave } from "../useSave";
import { AVAILABILITY, readPrice, writePrice } from "../words";

interface Props {
  locationId: number;
  choices: CatalogPage["choices"];
  /** Without one, this adds a new item. */
  offer: CatalogOffer | undefined;
  cancel: string;
  done: (message: string) => void;
  reload: () => void;
}

/** What the business says about one thing that it sells. */
export function ItemForm(props: Props) {
  const { locationId, choices, offer, cancel, done, reload } = props;
  const { business } = useBusinessData();
  const businessId = String(business.id);
  // The same for each attempt, so that a lost answer adds nothing twice.
  const [requestId] = useState(() => crypto.randomUUID());
  const [category, setCategory] = useState(offer?.category ?? "");
  const [price, setPrice] = useState(writePrice(offer?.price_cents ?? null));
  const [isPriceWrong, setIsPriceWrong] = useState(false);
  const [save, isSaving, error] = useSave();

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const read = (name: string) => data.get(name) as string;
    const cents = readPrice(price);
    setIsPriceWrong(cents === undefined);

    if (cents === undefined) {
      (form.elements.namedItem("price") as HTMLInputElement).focus();
      return;
    }

    const needs = (answer: string) =>
      choices.needs
        .map(({ value }) => value)
        .filter((value) => read(`need ${value}`) === answer);
    const facts: OfferFacts = {
      category,
      price_cents: cents,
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
        done(
          offer === undefined ? "The item was added." : "Saved and confirmed.",
        );
      },
    );
  }

  return (
    <>
      <form
        className="section panel-form"
        onSubmit={submit}
        aria-label={offer === undefined ? "Add an item" : "Edit item"}
      >
        <Field label="What is it?">
          {(control) => (
            <select
              {...control}
              required
              value={category}
              onChange={(event) => {
                setCategory(event.target.value);
              }}
            >
              <option value="">Choose one</option>
              {choices.categories.map(({ value, label }) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field
          label="Lowest price"
          prefix="$"
          hint={<PriceNote category={category} price={readPrice(price)} />}
          problem={
            isPriceWrong
              ? "Write a price such as 12 or 12.50, up to 100000."
              : undefined
          }
        >
          {(control) => (
            <input
              {...control}
              name="price"
              inputMode="decimal"
              autoComplete="off"
              value={price}
              onChange={(event) => {
                setPrice(event.target.value);
              }}
            />
          )}
        </Field>
        <Field label="Can people get it now?">
          {(control) => (
            <select
              {...control}
              name="availability"
              defaultValue={offer?.availability ?? "available"}
            >
              {Object.entries(AVAILABILITY).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>
        <fieldset className="questions">
          <legend>What it has</legend>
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
          <button type="submit" className="button primary" disabled={isSaving}>
            {isSaving
              ? "Saving…"
              : offer === undefined
                ? "Add this item"
                : "Save and confirm"}
          </button>
          <Link className="button" to={cancel}>
            Cancel
          </Link>
        </div>
      </form>
      {offer && <Remove offer={offer} done={done} reload={reload} />}
    </>
  );
}

interface NoteProps {
  category: string;
  price: number | null | undefined;
}

/** What the price means for the largest need with a limit. */
function PriceNote({ category, price }: NoteProps) {
  const { needs } = useBusinessData();
  const [found] = needs.opportunities
    .filter(
      ({ need }) => need.category === category && need.max_price_cents !== null,
    )
    .sort((a, b) => countMissing(b) - countMissing(a));
  const limit = found?.need.max_price_cents ?? null;
  const usual = "What one person pays at least. 0 is free.";

  if (found === undefined || limit === null || price == null) {
    return `${usual} Leave it empty if there is no usual price.`;
  }

  const { time_window: window } = found.need;
  const who = `People who look for this${window ? ` ${nameTime(window)}` : ""}`;

  return price > limit ? (
    <span className="gold">
      {who} pay up to ${writePrice(limit)}.
    </span>
  ) : (
    `This fits. ${who} pay up to $${writePrice(limit)}.`
  );
}

interface RemoveProps {
  offer: CatalogOffer;
  done: (message: string) => void;
  reload: () => void;
}

function Remove({ offer, done, reload }: RemoveProps) {
  const { business } = useBusinessData();
  const [isAsking, setIsAsking] = useState(false);
  const [save, isSaving, error] = useSave();

  return (
    <section className="section">
      <button
        type="button"
        className="button small"
        onClick={() => {
          setIsAsking(true);
        }}
      >
        Remove this item
      </button>
      {isAsking && (
        <Question
          title="Remove this item?"
          confirm="Remove it"
          keep="Keep it"
          isSaving={isSaving}
          error={error}
          reload={reload}
          no={() => {
            setIsAsking(false);
          }}
          yes={() => {
            save(
              () => removeOffer(String(business.id), offer),
              () => {
                done("The item was removed.");
              },
            );
          }}
        >
          Your business then no longer counts for it. You can’t undo this.
        </Question>
      )}
    </section>
  );
}
