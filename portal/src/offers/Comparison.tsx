import { useState } from "react";
import { Link } from "react-router";

import { Pane } from "../ui/Pane";
import { describeAtLeast } from "../words";
import { NAMES_OF_STATES, type PublishedOffer } from "./describe";

const MOST_OFFERS = 4;

interface Props {
  offers: PublishedOffer[];
  smallest: number;
  path: string;
}

/** The published offers beside each other, all on the same scale. */
export function Comparison({ offers, smallest, path }: Props) {
  const [isWhole, setIsWhole] = useState(false);
  const sorted = [...offers].sort((a, b) =>
    b.published_at.localeCompare(a.published_at),
  );
  const listed = isWhole ? sorted : sorted.slice(0, MOST_OFFERS);
  const most = Math.max(
    1,
    ...listed.flatMap(({ people }) => [
      people.told_at_least ?? 0,
      people.claimed,
    ]),
  );

  return (
    <Pane
      title="How your offers did"
      about="People at each step of your published offers"
      action={
        listed.length < offers.length && (
          <button
            type="button"
            className="button small"
            onClick={() => {
              setIsWhole(true);
            }}
          >
            Compare all {offers.length}
          </button>
        )
      }
    >
      <div className="comparison-row is-heading" aria-hidden="true">
        <span />
        <span>Told</span>
        <span>Claimed</span>
        <span>Used</span>
      </div>
      <ul>
        {listed.map(({ id, title, state, people }) => (
          <li key={id}>
            <Link className="comparison-row row" to={`${path}/${id}`}>
              <span>
                <strong>{title}</strong>{" "}
                <span className="muted">{NAMES_OF_STATES[state]}</span>
              </span>
              <Step
                name="told"
                text={describeAtLeast(people.told_at_least, smallest)}
                count={people.told_at_least ?? 0}
                most={most}
              />
              <Step
                name="claimed"
                text={String(people.claimed)}
                count={people.claimed}
                most={most}
              />
              <Step
                name="used"
                text={String(people.came)}
                count={people.came}
                most={most}
              />
            </Link>
          </li>
        ))}
      </ul>
    </Pane>
  );
}

interface StepProps {
  name: "told" | "claimed" | "used";
  text: string;
  count: number;
  most: number;
}

function Step({ name, text, count, most }: StepProps) {
  return (
    <span className="step-count">
      <b>{text}</b>
      <span className="sr-only"> {name}</span>
      <StepBar name={name} share={count / most} />
    </span>
  );
}

export function StepBar({ name, share }: { name: string; share: number }) {
  return (
    <span className="step-bar" aria-hidden="true">
      {share > 0 && (
        <i className={`is-${name}`} style={{ width: `${100 * share}%` }} />
      )}
    </span>
  );
}
