import { Link, useParams } from "react-router";

import type { CategoryDemand, WeekPart } from "../api";
import { useBusinessData } from "../BusinessData";
import { Change, Verdict } from "../charts/marks";
import { NotFound } from "../NotFound";
import { OldData } from "../OldData";
import { Page } from "../ui/Page";
import { Pane } from "../ui/Pane";
import { useIsNarrow } from "../ui/useMedia";
import { describeAtLeast } from "../words";
import { CategoryPanel } from "./CategoryPanel";
import { COVERED, type Covered, findCovers, nameCovers } from "./cover";
import { DemandChart, LastWeek, MiniBars } from "./DemandChart";
import { MarketTabs } from "./MarketTabs";
import { WEEK_PARTS } from "./needs";
import { Until } from "./Until";

/** How much people look for each category, week by week. */
export function Demand() {
  const { category: chosen } = useParams();
  const { business, demand } = useBusinessData();
  const isBeside = !useIsNarrow();
  const { categories, community, last_day: lastDay, mondays } = demand;
  const path = `/${business.id}/opportunities/demand`;
  const smallest = community.minimum_group_size;
  const top = (
    <>
      <MarketTabs businessId={business.id} />
      <Until place={community.name} day={lastDay} />
    </>
  );
  // The largest one is beside the list until somebody chooses.
  const shown =
    chosen === undefined
      ? categories[0]
      : categories.find(({ category }) => category === chosen);

  if (chosen !== undefined && shown === undefined) {
    return <NotFound />;
  }

  if (shown === undefined || mondays.length === 0) {
    return (
      <Page title="Market" top={top}>
        <Pane className="narrow">
          <div className="message">
            <h2>Not enough data yet</h2>
            <p className="soft">
              Demand shows up here after one whole week, from Monday to Sunday,
              with at least {smallest} searches, requests or answers.
            </p>
          </div>
        </Pane>
      </Page>
    );
  }

  return (
    <Page
      title="Market"
      top={top}
      details={{
        title: shown.category_label,
        children: <CategoryPanel category={shown} />,
        isOpen: chosen !== undefined,
        back: { to: path, label: "Categories" },
      }}
    >
      {demand.is_old && <OldData />}
      <Pane
        title="Local demand"
        about="Searches, requests and answers in each whole week. Somebody who comes back counts again."
        action={<LastWeek category={shown} smallest={smallest} />}
        className="has-chart"
      >
        <div className="pane-body">
          <DemandChart demand={demand} chosen={shown.category} height={262} />
        </div>
      </Pane>
      <section className="pane" aria-label="Categories">
        <div className="category-row is-heading" aria-hidden="true">
          <span>Category</span>
          <span>{mondays.length === 1 ? "Week" : "Weeks"}</span>
          <span>Change</span>
          <span>Weekdays</span>
          <span>Weekends</span>
          <span className="count">Now</span>
        </div>
        <ul>
          {categories.map((item) => (
            <li key={item.category}>
              <CategoryRow
                item={item}
                smallest={smallest}
                to={`${path}/${item.category}`}
                isShown={isBeside && item === shown}
              />
            </li>
          ))}
        </ul>
      </section>
    </Page>
  );
}

interface RowProps {
  item: CategoryDemand;
  smallest: number;
  to: string;
  isShown: boolean;
}

function CategoryRow({ item, smallest, to, isShown }: RowProps) {
  const covers = findCovers(item);

  return (
    <Link
      className="category-row row"
      to={to}
      aria-current={isShown || undefined}
    >
      <strong>{item.category_label}</strong>
      <span className="cover-line">{nameCovers(item)}</span>
      <MiniBars values={item.signs_at_least} />
      <Change trend={item.trend} />
      <CoverMark part="weekdays" covered={covers.weekdays} />
      <CoverMark part="weekend" covered={covers.weekend} />
      <span className="count">
        <b>
          {describeAtLeast(item.signs_at_least.at(-1) ?? null, smallest)}
        </b>
        <span className="sr-only"> last week</span>
      </span>
    </Link>
  );
}

function CoverMark({ part, covered }: { part: WeekPart; covered: Covered }) {
  const { fit, name } = COVERED[covered];

  return (
    <span className="cover-mark">
      {covered === "no_needs" ? (
        <span className="muted">{name}</span>
      ) : (
        <Verdict fit={fit}>{name}</Verdict>
      )}
      <span className="sr-only"> on {WEEK_PARTS[part].toLowerCase()} </span>
    </span>
  );
}
