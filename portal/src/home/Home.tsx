import { useState } from "react";
import { Link } from "react-router";

import { useBusinessData } from "../BusinessData";
import { Change } from "../charts/marks";
import { DemandChart, LastWeek } from "../market/DemandChart";
import { NeedKey, NeedRows } from "../market/NeedRows";
import { groupNeeds, SORTS } from "../market/needs";
import { Until } from "../market/Until";
import { OldData } from "../OldData";
import { findOwnWeek, listOwnCategories } from "../own";
import { Page } from "../ui/Page";
import { Pane } from "../ui/Pane";
import { useIsPhone } from "../ui/useMedia";
import { describeAtLeast } from "../words";
import { describeMain, findMainNeed } from "./headline";
import { OfferResults } from "./OfferResults";
import { listTasks, type Task } from "./tasks";

// The market has all of them.
const MOST_NEEDS = 5;
const MOST_TASKS = 4;

/** What is new in the area and in the business, and what to do about it. */
export function Home() {
  const { needs, offers } = useBusinessData();
  const isPhone = useIsPhone();
  const tasks = <Tasks key="tasks" />;
  const clock = <UnmetNeeds key="needs" />;

  return (
    <Page
      title="Home"
      className={offers === null ? "home is-wide" : "home"}
      top={<Until place={needs.community.name} day={needs.last_day} />}
    >
      {needs.is_old && <OldData />}
      {/* On the move the tasks come first. */}
      {isPhone ? [tasks, clock] : [clock, tasks]}
      <LocalDemand />
      {offers !== null && <OfferResults page={offers} />}
    </Page>
  );
}

function UnmetNeeds() {
  const { business, needs, catalog } = useBusinessData();
  const { opportunities, community } = needs;
  const smallest = community.minimum_group_size;
  const market = `/${business.id}/opportunities`;
  const main = findMainNeed(opportunities, catalog);
  const week = findOwnWeek(catalog);

  if (main === undefined) {
    return (
      <Pane className="unmet-needs">
        <div className="message">
          {needs.status === "not_enough_data" ? (
            <>
              <h2>Not enough data yet</h2>
              <p className="soft">
                What people miss shows up here when at least {smallest} of them
                ask for the same thing within four weeks.
              </p>
            </>
          ) : (
            <>
              <h2>Nothing is known to be missing</h2>
              <p className="soft">
                A shop that we know of fits each need of the last four weeks.
              </p>
            </>
          )}
        </div>
      </Pane>
    );
  }

  const sold = listOwnCategories(catalog);
  const groups = groupNeeds(
    [...opportunities].sort(
      (a, b) =>
        Number(sold.has(b.need.category)) - Number(sold.has(a.need.category)) ||
        SORTS.people.compare(a, b),
    ),
  );

  return (
    <Pane
      className="unmet-needs"
      isLead
      title={describeMain(main, catalog)}
      about={
        week === null
          ? "Unmet needs in your area. The numbers are people who found nothing in the last four weeks."
          : "Unmet needs in your area beside your opening hours. The numbers are people who found nothing in the last four weeks."
      }
      foot={
        <>
          <NeedKey hasHours={week !== null} />
          <Link className="link" to={market}>
            {groups.length > MOST_NEEDS
              ? `See all ${groups.length} needs`
              : "Open the market"}
          </Link>
        </>
      }
    >
      <NeedRows
        groups={groups.slice(0, MOST_NEEDS)}
        heading="Need"
        week={week}
        sold={sold}
        smallest={smallest}
        link={(id) => `${market}/${id}`}
      />
    </Pane>
  );
}

function Tasks() {
  const { business, needs, catalog, offers } = useBusinessData();
  const tasks = listTasks(needs.opportunities, catalog, offers);

  return (
    <Pane
      className="tasks"
      title="Needs you"
      action={
        <span className="muted">
          {tasks.length === 0 ? "Nothing open" : `${tasks.length} open`}
        </span>
      }
    >
      {tasks.length === 0 ? (
        <div className="message">
          <p className="soft">
            Everything is done. An offer for one of the needs would be a next
            step.
          </p>
          <Link className="button small" to={`/${business.id}/opportunities`}>
            Choose a need
          </Link>
        </div>
      ) : (
        <ol>
          {tasks.slice(0, MOST_TASKS).map((task, index) => (
            <TaskItem
              key={task.id}
              task={task}
              businessId={business.id}
              isFirst={index === 0}
            />
          ))}
        </ol>
      )}
    </Pane>
  );
}

interface TaskProps {
  task: Task;
  businessId: number;
  isFirst: boolean;
}

function TaskItem({ task, businessId, isFirst }: TaskProps) {
  const { title, about, action, path } = task;

  return (
    <li>
      <h3>{title}</h3>
      <p className="muted">{about}</p>
      <Link
        className={isFirst ? "button primary small" : "button small"}
        to={`/${businessId}/${path}`}
        aria-label={`${action}: ${title}`}
      >
        {action}
      </Link>
    </li>
  );
}

function LocalDemand() {
  const { demand } = useBusinessData();
  const { categories, community, mondays } = demand;
  const smallest = community.minimum_group_size;
  const [chosen, setChosen] = useState(categories[0]?.category);
  const [hinted, setHinted] = useState<string>();
  const shown =
    categories.find(({ category }) => category === chosen) ?? categories[0];

  if (shown === undefined || mondays.length === 0) {
    return (
      <Pane className="local-demand" title="Local demand">
        <p className="pane-body soft">
          The weeks show up here after the first whole one, with at least{" "}
          {smallest} searches, requests or answers.
        </p>
      </Pane>
    );
  }

  return (
    <Pane
      className="local-demand has-chart"
      title="Local demand"
      about="Searches, requests and answers in each week"
      action={<LastWeek category={shown} smallest={smallest} />}
    >
      <div className="demand-columns">
        <DemandChart
          demand={demand}
          chosen={shown.category}
          hinted={hinted}
          height={230}
        />
        <div
          className="category-choice"
          role="group"
          aria-label="Category in the chart"
        >
          {categories.map((item) => (
            <button
              key={item.category}
              type="button"
              aria-pressed={item === shown}
              onClick={() => {
                setChosen(item.category);
              }}
              onPointerEnter={() => {
                setHinted(item.category);
              }}
              onPointerLeave={() => {
                setHinted(undefined);
              }}
            >
              <span>{item.category_label}</span>{" "}
              <b>
                {describeAtLeast(item.signs_at_least.at(-1) ?? null, smallest)}
              </b>{" "}
              {item.trend.direction !== "not_enough_data" && (
                <Change trend={item.trend} />
              )}
            </button>
          ))}
        </div>
      </div>
    </Pane>
  );
}
