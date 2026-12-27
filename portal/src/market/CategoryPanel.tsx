import { Link } from "react-router";

import type { CategoryDemand, Direction } from "../api";
import { useBusinessData } from "../BusinessData";
import { Verdict } from "../charts/marks";
import { WeekBars } from "../charts/WeekBars";
import { DAYS_OF, describeUsualHours, findUsualHours } from "../day";
import { describeTrend } from "../evidence";
import { findOwnItem } from "../own";
import {
  describeAtLeast,
  describePrice,
  listWords,
  lowerFirst,
} from "../words";
import { COVERED, describeCovers, findCovers } from "./cover";
import {
  countMissing,
  describeWish,
  groupNeeds,
  nameNeed,
  type NeedGroup,
  WEEK_PARTS,
} from "./needs";

const HEADLINES: Record<Direction, string> = {
  up: "Demand is rising",
  down: "Demand is falling",
  steady: "Demand is steady",
  not_enough_data: "Too early to see a trend",
};

/** One category: its weeks, what is missing, and this business. */
export function CategoryPanel({ category }: { category: CategoryDemand }) {
  const { business, needs, demand } = useBusinessData();
  const smallest = demand.community.minimum_group_size;
  const covers = findCovers(category);
  const missing = groupNeeds(
    needs.opportunities.filter(({ need }) => need.category === category.category),
  );

  return (
    <>
      <section className="section">
        <h3 className="lead">{HEADLINES[category.trend.direction]}</h3>
        <p className="muted">
          {describeTrend(category)} {describeRank(category, demand.categories)}
        </p>
        <WeekBars
          name="Signs of demand"
          mondays={demand.mondays}
          values={category.signs_at_least}
          smallest={smallest}
          height={190}
        />
      </section>
      <section className="section">
        <h2>Is it covered?</h2>
        <dl className="covers">
          {(["weekdays", "weekend"] as const).map((part) => (
            <div key={part}>
              <dt className="muted">{WEEK_PARTS[part]}</dt>
              <dd>
                <Verdict fit={COVERED[covers[part]].fit}>
                  {COVERED[covers[part]].name}
                </Verdict>
              </dd>
            </div>
          ))}
        </dl>
        <p className="muted">{describeCovers(category)}</p>
      </section>
      {missing.length > 0 && (
        <section className="section">
          <h2>What people miss</h2>
          <ul className="facts">
            {missing.map((group) => (
              <Missing
                key={group[0].id}
                group={group}
                path={`/${business.id}/opportunities`}
                smallest={smallest}
              />
            ))}
          </ul>
        </section>
      )}
      <OwnBusiness category={category} />
    </>
  );
}

function describeRank(
  { category }: CategoryDemand,
  all: CategoryDemand[],
): string {
  const place = all.findIndex((item) => item.category === category);

  return all.length === 1
    ? ""
    : place === 0
      ? `It is the largest of ${all.length} categories.`
      : `It is number ${place + 1} of ${all.length} categories.`;
}

interface MissingProps {
  group: NeedGroup;
  path: string;
  smallest: number;
}

function Missing({ group, path, smallest }: MissingProps) {
  const main = group.reduce((most, item) =>
    countMissing(item) > countMissing(most) ? item : most,
  );
  const parts = group.map(({ need }) => WEEK_PARTS[need.week_part]);

  return (
    <li className="between">
      <div>
        <Link className="link" to={`${path}/${main.id}`}>
          {nameNeed(main.need)}
        </Link>
        <p className="muted">
          {listWords(parts.map((part, i) => (i === 0 ? part : part.toLowerCase())))}
          . {describeWish(main.need)}
        </p>
      </div>
      <p className="missing-count">
        <b>{describeAtLeast(main.people_at_least.not_found, smallest)}</b>
        <span className="muted">found nothing</span>
      </p>
    </li>
  );
}

function OwnBusiness({ category }: { category: CategoryDemand }) {
  const { business, catalog } = useBusinessData();

  if (catalog === null) {
    return null;
  }

  const own = findOwnItem(catalog, category.category);
  const hours =
    own?.location.hours.is_known === true
      ? findUsualHours(own.location.hours.week, [
          ...DAYS_OF.weekdays,
          ...DAYS_OF.weekend,
        ])
      : null;

  return (
    <section className="section">
      <h2>Your business</h2>
      <p className="soft">
        {own === undefined
          ? `You don’t list ${lowerFirst(category.category_label)}. `
          : `You sell this. Price: ${describePrice(
              own.offer.price_cents,
            ).toLowerCase()}. Hours: ${
              hours === null ? "not known" : describeUsualHours(hours)
            }. `}
        <Link className="link" to={`/${business.id}/catalog`}>
          Open your catalog
        </Link>
      </p>
    </section>
  );
}
