import type { Need } from "../api";
import { useBusinessData } from "../BusinessData";
import { describeExactPrice, findInitials, readPrice } from "../words";
import { Checks } from "./Checks";
import { countDays, countPlaces } from "./describe";
import type { Draft } from "./DraftForm";

interface Props {
  draft: Draft;
  need: Need;
  opportunityId: string;
}

/** The offer as people will see it, and if it answers their need. */
export function Preview({ draft, need, opportunityId }: Props) {
  const { business } = useBusinessData();
  const price = readPrice(draft.price);
  const [places, days] = [Number(draft.places), Number(draft.days)];

  return (
    <>
      <section className="section first" aria-label="What people will see">
        <h2>What people will see</h2>
        <div className="seen">
          <div className="seen-by">
            <span aria-hidden="true">{findInitials(business.name)}</span>
            <p>
              <strong>{business.name}</strong>
              <span className="muted">{need.category_label}</span>
            </p>
          </div>
          <h3>{draft.title || "Your title"}</h3>
          <p>{draft.details || "What people get."}</p>
          <div className="seen-foot">
            <p>
              <b>{describeExactPrice(price ?? null)}</b>
              <span className="muted">
                {countPlaces(places)}, {countDays(days)}
              </span>
            </p>
            <span className="seen-button" aria-hidden="true">
              Claim a place
            </span>
          </div>
        </div>
      </section>
      <section className="section">
        <h2>Does it answer the need?</h2>
        <Checks
          need={need}
          opportunityId={opportunityId}
          price={price}
          places={places}
        />
      </section>
    </>
  );
}
