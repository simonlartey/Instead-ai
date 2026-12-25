import { useCallback, useState } from "react";
import { useParams, useSearchParams } from "react-router";

import {
  type Choice,
  loadOpportunities,
  type Opportunity,
  type OpportunityPage,
} from "./api";
import { Problem } from "./Problem";
import { Sureness } from "./Sureness";
import { useLoad } from "./useLoad";
import {
  describeDay,
  describeDetails,
  describePeople,
  KINDS,
  LIMITS,
  TRENDS,
} from "./words";

const FILTERS = ["category", "time_window"];

export function OpportunityList() {
  const { businessId = "" } = useParams();

  // The key makes sure that nothing stays from another business.
  return <ListOf key={businessId} businessId={businessId} />;
}

function ListOf({ businessId }: { businessId: string }) {
  const [search, setSearch] = useSearchParams();
  const chosen = new URLSearchParams(
    FILTERS.map((name) => [name, search.get(name) ?? ""]).filter(
      ([, value]) => value !== "",
    ),
  ).toString();

  const load = useCallback(
    (signal: AbortSignal) => loadOpportunities(businessId, chosen, signal),
    [businessId, chosen],
  );
  const [loaded, retry] = useLoad(load);

  if (loaded.state === "failed") {
    return <Problem error={loaded.error} retry={retry} />;
  }

  const isLoading = loaded.state === "loading";
  const page = isLoading ? loaded.last : loaded.value;

  if (page === undefined) {
    return <p role="status">Loading what people can’t find…</p>;
  }

  function choose(name: string, value: string) {
    const next = new URLSearchParams(chosen);

    if (value === "") {
      next.delete(name);
    } else {
      next.set(name, value);
    }

    setSearch(next);
  }

  const { community, last_day: lastDay } = page;
  const heading = (
    <>
      <title>What people can’t find | Instead for business</title>
      <h1>What people can’t find in {community.name}</h1>
    </>
  );

  if (page.status === "not_enough_data" || lastDay === null) {
    return (
      <>
        {heading}
        <p>
          There is not enough data yet. A need shows up here when at least{" "}
          {community.minimum_group_size} people ask for the same thing within
          four weeks.
        </p>
      </>
    );
  }

  return (
    <>
      {heading}
      <p>
        From the four weeks up to {describeDay(lastDay)}. The surest
        gaps come first, and the score sorts each part.
      </p>
      {page.is_old && (
        <p className="old">
          <strong>This is not up to date.</strong> Newer days have not been
          counted yet, so some of it may have changed.
        </p>
      )}
      <div className="filters">
        <Select
          label="Category"
          all="All categories"
          value={search.get("category") ?? ""}
          choices={page.choices.categories}
          choose={(value) => {
            choose("category", value);
          }}
        />
        <Select
          label="Time"
          all="All times"
          value={search.get("time_window") ?? ""}
          choices={page.choices.time_windows}
          choose={(value) => {
            choose("time_window", value);
          }}
        />
        <p role="status">
          {isLoading
            ? "Loading…"
            : `${page.total} ${page.total === 1 ? "need" : "needs"}`}
        </p>
      </div>
      {!isLoading && (
        <Results
          key={chosen}
          first={page}
          businessId={businessId}
          chosen={chosen}
          retry={retry}
        />
      )}
      <p className="note">
        People are counted in steps of {community.minimum_group_size}, and
        smaller groups are never shown. The score only sorts this list. It does
        not predict sales.
      </p>
    </>
  );
}

interface ResultsProps {
  first: OpportunityPage;
  businessId: string;
  chosen: string;
  retry: () => void;
}

function Results({ first, businessId, chosen, retry }: ResultsProps) {
  const [items, setItems] = useState(first.opportunities);
  const [cursor, setCursor] = useState(first.next_cursor);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function showMore(after: string) {
    setIsLoading(true);
    setError(null);

    try {
      const query = new URLSearchParams(chosen);
      query.set("cursor", after);
      const page = await loadOpportunities(businessId, query.toString());
      setItems((shown) => [...shown, ...page.opportunities]);
      setCursor(page.next_cursor);
    } catch (problem) {
      setError(problem);
    } finally {
      setIsLoading(false);
    }
  }

  if (items.length === 0) {
    return (
      <p>
        {chosen === ""
          ? "Nothing is known to be missing here right now."
          : "Nothing fits these filters. Choose another category or time."}
      </p>
    );
  }

  return (
    <>
      <Table items={items} />
      {error !== null && <Problem error={error} retry={retry} />}
      {cursor !== null && error === null && (
        <button
          type="button"
          disabled={isLoading}
          onClick={() => void showMore(cursor)}
        >
          {isLoading ? "Loading…" : "Show more needs"}
        </button>
      )}
    </>
  );
}

interface SelectProps {
  label: string;
  all: string;
  value: string;
  choices: Choice[];
  choose: (value: string) => void;
}

function Select({ label, all, value, choices, choose }: SelectProps) {
  return (
    <label>
      {label}
      <select
        value={value}
        onChange={(event) => {
          choose(event.target.value);
        }}
      >
        <option value="">{all}</option>
        {choices.map((choice) => (
          <option key={choice.value} value={choice.value}>
            {choice.label}
          </option>
        ))}
      </select>
    </label>
  );
}

const COLUMNS = [
  "Need",
  "Asked for it",
  "Found nothing",
  "Trend",
  "How sure",
  "Score",
];

// The roles repeat what a table means, because a phone shows the rows as
// blocks and browsers then forget it.
function Table({ items }: { items: Opportunity[] }) {
  return (
    <table role="table">
      <thead role="rowgroup">
        <tr role="row">
          {COLUMNS.map((name) => (
            <th key={name} role="columnheader" scope="col">
              {name}
            </th>
          ))}
        </tr>
      </thead>
      {Object.entries(KINDS).map(([kind, title]) => {
        const rows = items.filter((item) => item.kind === kind);

        return (
          rows.length > 0 && (
            <tbody key={kind} role="rowgroup">
              <tr role="row" className="kind">
                <th role="rowheader" scope="rowgroup" colSpan={COLUMNS.length}>
                  {title}
                </th>
              </tr>
              {rows.map((item) => (
                <Row key={item.id} item={item} />
              ))}
            </tbody>
          )
        );
      })}
    </table>
  );
}

function Row({ item }: { item: Opportunity }) {
  const limit = item.kind === "partly_covered" && LIMITS[item.cover];

  return (
    <tr role="row">
      <th role="rowheader" scope="row">
        {item.need.category_label}
        <span className="details">{describeDetails(item.need)}</span>
        {limit && <span className="details">{limit}</span>}
      </th>
      <td role="cell" data-label="Asked for it">
        {describePeople(item.people_at_least.asked)}
      </td>
      <td role="cell" data-label="Found nothing">
        {describePeople(item.people_at_least.not_found)}
      </td>
      <td role="cell" data-label="Trend">
        {TRENDS[item.trend.direction]}
      </td>
      <td role="cell" data-label="How sure">
        <Sureness level={item.sureness} />
      </td>
      <td role="cell" data-label="Score" className="score">
        {item.score}
      </td>
    </tr>
  );
}
