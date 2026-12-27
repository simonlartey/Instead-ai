import { type CSSProperties, Fragment } from "react";

import type { HoursFacts, Opportunity, WeekPart } from "../api";
import { spanStyle } from "../charts/marks";
import {
  describeRange,
  describeUsualHours,
  findUsualHours,
  WINDOWS,
} from "../day";
import { describeAtLeast } from "../words";
import {
  countMissing,
  findSlot,
  type Slot,
  type Time,
  WEEK_PARTS,
} from "./needs";

const TIMES: Record<Time, { name: string; about: string }> = {
  morning: name("morning"),
  afternoon: name("afternoon"),
  evening: name("evening"),
  late_night: name("late_night"),
  any: { name: "Any time", about: "Not named" },
};

function name(window: keyof typeof WINDOWS) {
  return {
    name: WINDOWS[window].name,
    about: describeRange(WINDOWS[window].hours),
  };
}

const EVERY_DAY = [0, 1, 2, 3, 4, 5, 6];

interface Props {
  needs: Opportunity[];
  week: HoursFacts["week"] | null;
  smallest: number;
  chosen: Slot | null;
  choose: (slot: Slot | null) => void;
}

/** When people find nothing. Each field filters the list below. */
export function TimeMap({ needs, week, smallest, chosen, choose }: Props) {
  const most = Math.max(1, ...needs.map(countMissing));
  const hours = week && findUsualHours(week, EVERY_DAY);
  const [first] = hours?.ranges ?? [];

  return (
    <div className="time-map">
      <span />
      {Object.entries(TIMES).map(([time, { name, about }]) => (
        <span key={time} className="time-name">
          <strong>{name}</strong>
          <span>{about}</span>
        </span>
      ))}
      {(Object.keys(WEEK_PARTS) as WeekPart[]).map((part) => (
        <Fragment key={part}>
          <span className="part-name">{WEEK_PARTS[part]}</span>
          {(Object.keys(TIMES) as Time[]).map((time) => {
            const slot: Slot = `${part}.${time}`;

            return (
              <Field
                key={slot}
                about={`${WEEK_PARTS[part]}, ${TIMES[time].name}`}
                needs={needs.filter((item) => findSlot(item) === slot)}
                most={most}
                smallest={smallest}
                isChosen={chosen === slot}
                choose={() => {
                  choose(chosen === slot ? null : slot);
                }}
              />
            );
          })}
        </Fragment>
      ))}
      {hours && first && (
        <>
          <span className="part-name muted">You open</span>
          <span className="own-hours">
            {hours.ranges.map((range) => (
              <i key={range[0]} style={spanStyle(range)} />
            ))}
            <span style={{ left: (spanStyle(first) as CSSProperties).left }}>
              {describeUsualHours(hours)}
            </span>
          </span>
        </>
      )}
    </div>
  );
}

interface FieldProps {
  about: string;
  needs: Opportunity[];
  most: number;
  smallest: number;
  isChosen: boolean;
  choose: () => void;
}

function Field(props: FieldProps) {
  const { about, needs, most, smallest, isChosen, choose } = props;
  const [largest] = [...needs].sort(
    (a, b) => countMissing(b) - countMissing(a),
  );

  if (largest === undefined) {
    return (
      <span className="field is-empty">
        <span className="sr-only">{about}: nothing to show</span>
      </span>
    );
  }

  const share = countMissing(largest) / most;
  const shade = share > 0.95 ? "is-most" : share > 0.7 ? "is-many" : "is-some";

  return (
    <button
      type="button"
      className={`field ${shade}`}
      aria-pressed={isChosen}
      onClick={choose}
    >
      <span className="sr-only">{about}: </span>
      <b>{describeAtLeast(largest.people_at_least.not_found, smallest)}</b>
      <span className="sr-only"> found nothing, </span>
      <span>
        {needs.length === 1
          ? shorten(largest.need.category_label)
          : `${needs.length} needs`}
      </span>
    </button>
  );
}

/** The full name is in the list below. A field has room for a word or two. */
function shorten(label: string): string {
  return label.split(/ and | or /)[0] ?? label;
}
