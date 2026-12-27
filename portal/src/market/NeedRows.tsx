import type { ReactNode } from "react";
import { Link } from "react-router";

import type { HoursFacts, Opportunity, WeekPart } from "../api";
import {
  Certainty,
  DayLines,
  DayTicks,
  OpenHours,
  spanStyle,
} from "../charts/marks";
import { DAY, findUsualHours, type UsualHours, WINDOWS } from "../day";
import { describeAtLeast, LIMITS } from "../words";
import {
  countMissing,
  describeWish,
  type NeedGroup,
  WEEK_PARTS,
} from "./needs";

interface Props {
  groups: NeedGroup[];
  /** Above the names. */
  heading: ReactNode;
  week: HoursFacts["week"] | null;
  /** The categories that this business sells. */
  sold: Set<string>;
  smallest: number;
  shown?: Opportunity | undefined;
  hasCertainty?: boolean;
  link: (id: string) => string;
}

/** Each need on one day, with the hours of this business behind it. */
export function NeedRows(props: Props) {
  const { groups, heading, week, sold, smallest, shown, link } = props;
  const hours = week && findUsualHours(week, [0, 1, 2, 3, 4, 5, 6]);

  return (
    <div className="need-rows">
      <div className="need-row is-heading">
        <span>{heading}</span>
        <DayTicks />
        <span className="count" aria-hidden="true">
          Weekdays
        </span>
        <span className="count" aria-hidden="true">
          Weekends
        </span>
      </div>
      <ul>
        {groups.map((group) => (
          <li key={group[0].id}>
            <NeedRow
              group={group}
              hours={hours}
              isSold={sold.has(group[0].need.category)}
              smallest={smallest}
              shown={shown}
              hasCertainty={props.hasCertainty}
              link={link}
            />
          </li>
        ))}
      </ul>
    </div>
  );
}

interface RowProps {
  group: NeedGroup;
  hours: UsualHours | null;
  isSold: boolean;
  smallest: number;
  shown: Opportunity | undefined;
  hasCertainty: boolean | undefined;
  link: (id: string) => string;
}

function NeedRow(props: RowProps) {
  const { group, hours, isSold, smallest, shown, hasCertainty, link } = props;
  const isShown = group.some(({ id }) => id === shown?.id);
  const main = group.reduce((most, item) =>
    countMissing(item) > countMissing(most) ? item : most,
  );
  const { need, kind, cover } = main;
  const limit = kind === "partly_covered" && LIMITS[cover];

  return (
    <Link
      className="need-row row"
      to={link(main.id)}
      aria-current={isShown || undefined}
    >
      <span className="need-name">
        <strong>{need.category_label}</strong>{" "}
        <span className="muted">{describeWish(need)}</span>{" "}
        {limit && <span className="muted">{limit} </span>}
        {hasCertainty && <Certainty level={main.sureness} />}
      </span>
      <span className="track" aria-hidden="true">
        <DayLines />
        <OpenHours ranges={hours?.ranges ?? null} />
        <i
          className={[
            "missing",
            isSold && "is-sold",
            need.time_window === null && "is-any",
          ]
            .filter(Boolean)
            .join(" ")}
          style={spanStyle(
            need.time_window === null ? DAY : WINDOWS[need.time_window].hours,
          )}
        />
      </span>
      {(Object.keys(WEEK_PARTS) as WeekPart[]).map((part) => (
        <Count
          key={part}
          part={part}
          item={group.find((item) => item.need.week_part === part)}
          smallest={smallest}
        />
      ))}
    </Link>
  );
}

interface CountProps {
  part: WeekPart;
  item: Opportunity | undefined;
  smallest: number;
}

function Count({ part, item, smallest }: CountProps) {
  const days = WEEK_PARTS[part].toLowerCase();

  if (item === undefined) {
    return (
      <span className="count">
        <b aria-hidden="true">–</b>
        <span className="sr-only">, nothing to show on {days}</span>
      </span>
    );
  }

  const count = item.people_at_least.not_found;

  return (
    <span className="count">
      <b aria-hidden="true">{count === null ? `<${smallest}` : `${count}+`}</b>
      <span className="sr-only">
        , {describeAtLeast(count, smallest)} found nothing on {days}
      </span>
    </span>
  );
}

export function NeedKey({ hasHours }: { hasHours: boolean }) {
  return (
    <div className="key">
      {hasHours && (
        <span>
          <i className="open-hours" />
          You are open
        </span>
      )}
      <span>
        <i className="missing is-sold" />
        Missing, and you sell it
      </span>
      <span>
        <i className="missing" />
        Missing, other category
      </span>
    </div>
  );
}
