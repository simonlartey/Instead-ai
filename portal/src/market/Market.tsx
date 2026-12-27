import { Link, useParams, useSearchParams } from "react-router";

import type { DemandPage, Opportunity } from "../api";
import { useBusinessData } from "../BusinessData";
import { OldData } from "../OldData";
import { findOwnWeek } from "../own";
import { Page } from "../ui/Page";
import { Pane } from "../ui/Pane";
import { useIsNarrow } from "../ui/useMedia";
import { describeAtLeast } from "../words";
import { findCovers } from "./cover";
import { EvidencePanel } from "./EvidencePanel";
import { MarketTabs } from "./MarketTabs";
import { NeedKey, NeedRows } from "./NeedRows";
import { findSlot, groupNeeds, type Slot, type Sort, SORTS } from "./needs";
import { TimeMap } from "./TimeMap";
import { Until } from "./Until";

/** What people in the area can't find, and what each need rests on. */
export function Market() {
  const { opportunityId } = useParams();
  const { business, needs, demand, catalog } = useBusinessData();
  const filters = useFilters();
  const isBeside = !useIsNarrow();
  const { community, last_day: lastDay, opportunities } = needs;
  const smallest = community.minimum_group_size;
  const top = (
    <>
      <MarketTabs businessId={business.id} />
      <Until place={community.name} day={lastDay} />
    </>
  );

  if (needs.status === "not_enough_data") {
    return (
      <Page title="Market" top={top}>
        <Pane className="narrow">
          <div className="message">
            <h2>Not enough data yet</h2>
            <p>
              A need shows up here when at least {smallest} people ask for the
              same thing within four weeks.
            </p>
          </div>
        </Pane>
      </Page>
    );
  }

  const sold = new Set(
    catalog?.locations.flatMap(({ offers }) =>
      offers.map(({ category }) => category),
    ),
  );
  const inScope = opportunities.filter(
    ({ need }) => !filters.isOwn || sold.has(need.category),
  );
  const listed = inScope
    .filter((item) => filters.slot === null || findSlot(item) === filters.slot)
    .sort(SORTS[filters.sort].compare);
  const groups = groupNeeds(listed);
  // The first one is beside the list until somebody chooses.
  const shown =
    opportunityId === undefined
      ? listed[0]
      : opportunities.find(({ id }) => id === opportunityId);
  const week = findOwnWeek(catalog);
  const link = (id: string) =>
    `/${business.id}/opportunities/${id}${filters.search}`;

  return (
    <Page
      title="Market"
      top={top}
      details={
        shown === undefined && opportunityId === undefined
          ? undefined
          : {
              title: "Evidence",
              action: shown &&
                business.permissions.includes("manage_offers") && (
                  <Link
                    className="button primary small"
                    to={`/${business.id}/offers/new/${shown.id}`}
                  >
                    Write an offer
                  </Link>
                ),
              children: shown ? (
                <EvidencePanel found={shown} link={link} />
              ) : (
                <GoneNeed />
              ),
              isOpen: opportunityId !== undefined,
              back: {
                to: `/${business.id}/opportunities${filters.search}`,
                label: "Needs",
              },
            }
      }
    >
      {needs.is_old && <OldData />}
      <Pane
        title="When people find nothing"
        about="People in the last four weeks. Choose a time to filter the needs."
        action={
          filters.slot !== null && (
            <button
              type="button"
              className="button small"
              onClick={() => {
                filters.change({ when: null });
              }}
            >
              Show all times
            </button>
          )
        }
      >
        <TimeMap
          needs={inScope}
          week={week}
          smallest={smallest}
          chosen={filters.slot}
          choose={(slot) => {
            filters.change({ when: slot });
          }}
        />
      </Pane>
      <section className="pane" aria-label="Unmet needs">
        <header className="pane-top list-tools">
          <div className="choices" role="group" aria-label="Which needs">
            <button
              type="button"
              aria-pressed={!filters.isOwn}
              onClick={() => {
                filters.change({ show: null });
              }}
            >
              Whole market
            </button>
            <button
              type="button"
              aria-pressed={filters.isOwn}
              onClick={() => {
                filters.change({ show: "own" });
              }}
            >
              What you sell
            </button>
          </div>
          <label className="sort">
            <span>Sort by</span>
            <select
              value={filters.sort}
              onChange={(event) => {
                filters.change({ sort: event.target.value });
              }}
            >
              {Object.entries(SORTS).map(([value, { name }]) => (
                <option key={value} value={value}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        </header>
        {groups.length > 0 ? (
          <>
            <NeedRows
              groups={groups}
              heading={
                <span role="status">
                  {groups.length} unmet{" "}
                  {groups.length === 1 ? "need" : "needs"}
                </span>
              }
              week={week}
              sold={sold}
              smallest={smallest}
              shown={isBeside ? shown : undefined}
              hasCertainty
              link={link}
            />
            <footer className="pane-foot">
              <NeedKey hasHours={week !== null} />
            </footer>
          </>
        ) : (
          <NoNeeds
            hasOthers={opportunities.length > 0}
            smallest={smallest}
            reset={() => {
              filters.change({ when: null, show: null });
            }}
          />
        )}
      </section>
      {filters.slot === null && !filters.isOwn && (
        <Covered
          path={`/${business.id}/opportunities/demand`}
          demand={demand}
          needs={opportunities}
          smallest={smallest}
        />
      )}
    </Page>
  );
}

/** The choices above the list. They stay in the address. */
function useFilters() {
  const [query, setQuery] = useSearchParams();
  const sort = query.get("sort") ?? "";

  return {
    slot: query.get("when") as Slot | null,
    isOwn: query.get("show") === "own",
    sort: sort in SORTS ? (sort as Sort) : "people",
    search: query.size === 0 ? "" : `?${query.toString()}`,
    change(values: Record<string, string | null>) {
      const next = new URLSearchParams(query);

      for (const [name, value] of Object.entries(values)) {
        if (value === null) {
          next.delete(name);
        } else {
          next.set(name, value);
        }
      }

      setQuery(next, { replace: true, preventScrollReset: true });
    },
  } as const;
}

function GoneNeed() {
  return (
    <div className="message" role="alert">
      <h2>This need is not on the list any more</h2>
      <p>It may be covered now, or too few people asked in the last weeks.</p>
    </div>
  );
}

interface NoNeedsProps {
  hasOthers: boolean;
  smallest: number;
  reset: () => void;
}

function NoNeeds({ hasOthers, smallest, reset }: NoNeedsProps) {
  return hasOthers ? (
    <div className="message" role="status">
      <h2>No unmet need here</h2>
      <p className="soft">
        Either something fits, or fewer than {smallest} people miss it, and
        then we don’t show it.
      </p>
      <button type="button" className="button" onClick={reset}>
        Show all needs
      </button>
    </div>
  ) : (
    <div className="message">
      <h2>Nothing is known to be missing</h2>
      <p className="soft">
        A shop that we know of fits each need of the last four weeks.
      </p>
    </div>
  );
}

interface CoveredProps {
  path: string;
  demand: DemandPage;
  needs: Opportunity[];
  smallest: number;
}

/** Categories where all that people look for is there. */
function Covered({ path, demand, needs, smallest }: CoveredProps) {
  const covered = demand.categories.filter((item) => {
    const covers = Object.values(findCovers(item));

    return (
      covers.includes("all") &&
      covers.every((cover) => cover === "all" || cover === "no_needs") &&
      !needs.some(({ need }) => need.category === item.category)
    );
  });

  if (covered.length === 0) {
    return null;
  }

  return (
    <Pane
      title="Already covered"
      about="People look for these too, but a shop we know of fits."
    >
      <ul className="covered">
        {covered.map(({ category, category_label: name, signs_at_least }) => (
          <li key={category}>
            <Link className="link" to={`${path}/${category}`}>
              {name}
            </Link>
            <span className="muted">
              {describeAtLeast(signs_at_least.at(-1) ?? null, smallest)}{" "}
              searches, requests and answers last week
            </span>
          </li>
        ))}
      </ul>
    </Pane>
  );
}
