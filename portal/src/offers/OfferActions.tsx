import { useState } from "react";
import { Link } from "react-router";

import {
  moveOffer,
  type OfferAction,
  type OffersPage,
  type OwnOffer,
} from "../api";
import { useBusinessData } from "../BusinessData";
import { Question } from "../ui/Question";
import { useNotify } from "../ui/useNotify";
import { useSave } from "../useSave";
import { ACTIONS } from "./describe";

// What moves the offer on. The other steps are less often what is wanted.
const MAIN: OfferAction[] = ["submit", "publish", "end"];

interface Props {
  offer: OwnOffer;
  page: OffersPage;
}

/** The next step, beside the state. */
export function MainAction({ offer, page }: Props) {
  const action = offer.actions.find((item) => MAIN.includes(item));

  return (
    action && (
      <ActionButton
        offer={offer}
        page={page}
        action={action}
        className={action === "end" ? "button small" : "button primary small"}
      />
    )
  );
}

/** Everything else that is possible now. */
export function OtherActions({ offer, page }: Props) {
  const { business } = useBusinessData();
  const others = offer.actions.filter((action) => !MAIN.includes(action));

  if (others.length === 0 && offer.state !== "draft") {
    return null;
  }

  return (
    <div className="actions">
      {offer.state === "draft" && (
        <Link
          className="button small"
          to={`/${business.id}/offers/${offer.id}/edit`}
        >
          Change
        </Link>
      )}
      {others.map((action) => (
        <ActionButton
          key={action}
          offer={offer}
          page={page}
          action={action}
          className="button small"
        />
      ))}
    </div>
  );
}

interface ButtonProps extends Props {
  action: OfferAction;
  className: string;
}

/** A step that asks first, because none of them can be undone as easily. */
function ActionButton({ offer, page, action, className }: ButtonProps) {
  const { business, reload } = useBusinessData();
  const notify = useNotify();
  const [isAsking, setIsAsking] = useState(false);
  const [save, isSaving, error] = useSave();
  const words = ACTIONS[action];

  return (
    <>
      <button
        type="button"
        className={className}
        onClick={() => {
          setIsAsking(true);
        }}
      >
        {words.name}
      </button>
      {isAsking && (
        <Question
          title={words.name}
          confirm={words.confirm}
          keep="Not now"
          isSaving={isSaving}
          error={error}
          reload={reload}
          no={() => {
            setIsAsking(false);
          }}
          yes={() => {
            save(
              () => moveOffer(String(business.id), offer, action),
              () => {
                setIsAsking(false);
                notify(words.done);
                reload();
              },
            );
          }}
        >
          <strong>{offer.title}.</strong>{" "}
          {words.ask(offer, page.business.is_synthetic)}
        </Question>
      )}
    </>
  );
}
