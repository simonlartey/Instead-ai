import { type SubmitEvent, useState } from "react";
import { Link, useNavigate } from "react-router";

import {
  addLimitedOffer,
  changeLimitedOffer,
  type LimitedOffer,
  type Need,
  type OffersPage,
} from "../api";
import { useBusinessData } from "../BusinessData";
import { describeTerms, nameNeed } from "../market/needs";
import { SaveProblem } from "../SaveProblem";
import { Field } from "../ui/Field";
import { Page } from "../ui/Page";
import { Pane } from "../ui/Pane";
import { useNotify } from "../ui/useNotify";
import { useSave } from "../useSave";
import { describeAtLeast, readPrice, writePrice } from "../words";
import { suggestTitle } from "./describe";
import { Preview } from "./Preview";

/** All as it was typed. */
export interface Draft {
  title: string;
  details: string;
  price: string;
  places: string;
  days: string;
  goal: string;
  location: string;
}

function startDraft(
  need: Need,
  { location_ids: locations }: OffersPage,
  offer: LimitedOffer | undefined,
): Draft {
  return {
    title: offer?.title ?? suggestTitle(need),
    details: offer?.details ?? "",
    price: writePrice(offer ? offer.price_cents : need.max_price_cents),
    places: String(offer?.capacity ?? 20),
    days: String(offer?.runs_days ?? 14),
    goal: String(offer?.interest_goal ?? ""),
    location: String(offer?.location_id ?? locations[0]),
  };
}

interface Props {
  title: string;
  page: OffersPage;
  opportunityId: string;
  need: Need;
  /** Without one, this writes a new draft. */
  offer?: LimitedOffer;
  /** Where to go without saving, and afterwards. */
  back: string;
  next: string;
}

/** The page on which a draft is written, with its preview beside it. */
export function DraftForm(props: Props) {
  const { title, page, opportunityId, need, offer, back, next } = props;
  const { business, reload } = useBusinessData();
  const notify = useNotify();
  const navigate = useNavigate();
  // The same for each attempt, so that a lost answer adds nothing twice.
  const [requestId] = useState(() => crypto.randomUUID());
  const [draft, setDraft] = useState(() => startDraft(need, page, offer));
  const [isPriceWrong, setIsPriceWrong] = useState(false);
  const [save, isSaving, error] = useSave();

  /** What each control needs to show and change one part of the draft. */
  function edit(name: keyof Draft) {
    return {
      name,
      value: draft[name],
      onChange: ({ target }: { target: { value: string } }) => {
        setDraft((old) => ({ ...old, [name]: target.value }));
      },
    };
  }

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const price = readPrice(draft.price);
    setIsPriceWrong(price === undefined);

    if (price === undefined) {
      const { elements } = event.currentTarget;
      (elements.namedItem("price") as HTMLInputElement).focus();
      return;
    }

    const businessId = String(business.id);
    const facts = {
      location_id: Number(draft.location),
      title: draft.title,
      details: draft.details,
      price_cents: price,
      capacity: Number(draft.places),
      interest_goal: draft.goal === "" ? null : Number(draft.goal),
      runs_days: Number(draft.days),
    };

    save(
      () =>
        offer === undefined
          ? addLimitedOffer(businessId, opportunityId, requestId, facts)
          : changeLimitedOffer(businessId, offer, facts),
      () => {
        reload();
        void navigate(next);
        notify("The draft was saved.");
      },
    );
  }

  return (
    <Page
      title={title}
      className="draft-page"
      details={{
        title: "Before you publish",
        children: (
          <Preview draft={draft} need={need} opportunityId={opportunityId} />
        ),
      }}
    >
      <form className="draft-form" onSubmit={submit} aria-label={title}>
        <AnsweredNeed
          need={need}
          opportunityId={opportunityId}
          canChange={offer === undefined}
        />
        <Pane title="What you offer">
          <div className="fields">
            <Field label="Title">
              {(control) => (
                <input
                  {...control}
                  {...edit("title")}
                  required
                  maxLength={80}
                  autoComplete="off"
                />
              )}
            </Field>
            <Field label="What do people get?">
              {(control) => (
                <textarea
                  {...control}
                  {...edit("details")}
                  required
                  rows={3}
                  maxLength={600}
                />
              )}
            </Field>
            {page.location_ids.length > 1 && (
              <Field label="Where?">
                {(control) => (
                  <select {...control} {...edit("location")}>
                    {page.location_ids.map((location, index) => (
                      <option key={location} value={location}>
                        Location {index + 1}
                      </option>
                    ))}
                  </select>
                )}
              </Field>
            )}
          </div>
        </Pane>
        <Pane title="Price and places">
          <div className="fields is-pair">
            <Field
              label="Price"
              prefix="$"
              hint="Paid at your counter. 0 is free. Leave it empty if it differs."
              problem={
                isPriceWrong
                  ? "Write a price such as 12 or 12.50, up to 100000."
                  : undefined
              }
            >
              {(control) => (
                <input
                  {...control}
                  {...edit("price")}
                  inputMode="decimal"
                  autoComplete="off"
                />
              )}
            </Field>
            <Field label="Places" hint="How many people can take it.">
              {(control) => (
                <input
                  {...control}
                  {...edit("places")}
                  type="number"
                  required
                  min={1}
                  max={1000}
                />
              )}
            </Field>
          </div>
        </Pane>
        <Pane title="Days and interest">
          <div className="fields is-pair">
            <Field
              label="Days"
              hint="Counted from the day on which you publish it."
            >
              {(control) => (
                <input
                  {...control}
                  {...edit("days")}
                  type="number"
                  required
                  min={1}
                  max={60}
                />
              )}
            </Field>
            <Field
              label="Interest needed first"
              hint={`Optional. You can publish it when this many people want it, at least ${page.smallest_goal}.`}
            >
              {(control) => (
                <input
                  {...control}
                  {...edit("goal")}
                  type="number"
                  min={page.smallest_goal}
                  max={1000}
                />
              )}
            </Field>
          </div>
        </Pane>
        <SaveProblem error={error} reload={reload} />
        <div className="actions">
          <Link className="button" to={back}>
            Cancel
          </Link>
          <button type="submit" className="button primary" disabled={isSaving}>
            {isSaving ? "Saving…" : "Save the draft"}
          </button>
        </div>
      </form>
    </Page>
  );
}

interface AnsweredProps {
  need: Need;
  opportunityId: string;
  canChange: boolean;
}

function AnsweredNeed({ need, opportunityId, canChange }: AnsweredProps) {
  const { business, needs } = useBusinessData();
  const found = needs.opportunities.find(({ id }) => id === opportunityId);

  return (
    <section className="pane answered" aria-label="Answers this need">
      <div>
        <p className="muted">Answers this need</p>
        <strong>{nameNeed(need)}</strong>
        <p className="soft">{describeTerms(need)}</p>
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
      {canChange && (
        <Link className="button small" to={`/${business.id}/offers/new`}>
          Change
        </Link>
      )}
    </section>
  );
}
