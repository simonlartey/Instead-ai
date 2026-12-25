import { useCallback, type ReactNode } from "react";
import { Link, useLocation, useParams } from "react-router";

import { loadEvidence, type Evidence } from "./api";
import {
  describeDemand,
  describeDistance,
  describeFit,
  describeProblems,
  describeSupply,
  describeTrend,
  DOUBTS,
  PARTS,
} from "./evidence";
import { OldData } from "./OldData";
import { Problem } from "./Problem";
import { Sureness } from "./Sureness";
import { useLoad } from "./useLoad";
import { describeDay, describeDetails, describePeople } from "./words";

export function EvidencePage() {
  const { businessId = "", opportunityId = "" } = useParams();
  const load = useCallback(
    (signal: AbortSignal) => loadEvidence(businessId, opportunityId, signal),
    [businessId, opportunityId],
  );
  const [loaded, retry] = useLoad(load);
  const page =
    loaded.state === "ready" && loaded.value.last_day !== null
      ? { ...loaded.value, day: describeDay(loaded.value.last_day) }
      : null;

  return (
    <>
      <BackToList />
      {loaded.state === "loading" && (
        <p role="status">Loading what this need rests on…</p>
      )}
      {loaded.state === "failed" && (
        <Problem error={loaded.error} retry={retry} />
      )}
      {page && (
        <>
          <Summary found={page.opportunity} day={page.day} />
          <p>
            <Link className="main button" to={`/${businessId}/offers/new/${opportunityId}`}>
              Write an offer for this
            </Link>
          </p>
          {page.is_old && <OldData />}
          <Offers found={page.opportunity} />
          <HowSure found={page.opportunity} />
          <Score found={page.opportunity} />
          <Weeks found={page.opportunity} />
          <Groups found={page.opportunity} />
          <p className="note">
            People are counted in steps of {page.community.minimum_group_size},
            and smaller groups are never shown.
          </p>
        </>
      )}
    </>
  );
}

/** Go back to the list with the filters that were chosen there. */
function BackToList() {
  const state: unknown = useLocation().state;
  const search =
    typeof state === "object" && state !== null && "search" in state
      ? String(state.search)
      : "";

  return (
    <p>
      <Link to={{ pathname: "..", search }} relative="path">
        All needs
      </Link>
    </p>
  );
}

interface Props {
  found: Evidence;
}

function Summary({ found, day }: Props & { day: string }) {
  const { need } = found;

  return (
    <>
      <title>{`${need.category_label} | Instead for business`}</title>
      <h1>{need.category_label}</h1>
      <p className="wish">{describeDetails(need)}</p>
      <p className="lead">
        {describeDemand(found)} {describeSupply(found)}
      </p>
      <p>
        From the four weeks up to {day}. One person can be in more than one of
        these numbers.
      </p>
    </>
  );
}

function Offers({ found }: Props) {
  const { supply, need } = found;

  return (
    <section>
      <h2>Offers we compared</h2>
      <p>
        {supply.offers === 0
          ? "None. We don’t know of any offer in this category here."
          : `This rests on ${supply.known_offers} of ${supply.offers} ` +
            `${supply.offers === 1 ? "offer" : "offers"} with clear answers. ` +
            "There may be shops that we don’t know."}
      </p>
      {supply.checked.length > 0 && (
        <Table
          columns={["Shop", "Does it fit?", "Why", "Distance", "Confirmed"]}
          rows={supply.checked.map((offer) => [
            <>
              {offer.business ?? "An offer that is gone"}
              {offer.is_yours && <span className="details">Your business</span>}
            </>,
            describeFit(offer),
            <ul key="why">
              {describeProblems(offer, need).map((text) => (
                <li key={text}>{text}</li>
              ))}
            </ul>,
            describeDistance(offer.distance_meters),
            offer.confirmed_on ? describeDay(offer.confirmed_on) : "Never",
          ])}
        />
      )}
    </section>
  );
}

function HowSure({ found }: Props) {
  return (
    <section>
      <h2>How sure we are</h2>
      <p>
        <Sureness level={found.sureness} />
      </p>
      {found.doubts.length === 0 ? (
        <p>We found no reason to doubt it.</p>
      ) : (
        <ul>
          {found.doubts.map((doubt) => (
            <li key={doubt}>{DOUBTS[doubt]}</li>
          ))}
        </ul>
      )}
      <p>
        This stands beside the score and does not change it, so a need with
        many people stays visible even if we know little about the shops.
      </p>
    </section>
  );
}

function Score({ found }: Props) {
  const names = ["demand", "unmet", "trend"] as const;
  const total = names
    .filter((name) => found.parts[name] !== null)
    .reduce((sum, name) => sum + found.weights[name], 0);

  return (
    <section>
      <h2>Score: {found.score} of 100</h2>
      <p>
        The score only sorts the list. It is not a forecast of sales or
        customers.
      </p>
      <Table
        columns={["Part", "What it is", "Points", "Share of the score"]}
        rows={names.map((name) => {
          const points = found.parts[name];
          const [title, text] = PARTS[name];

          return [
            title,
            text,
            points === null ? "Not enough data" : `${points} of 100`,
            points === null
              ? "Left out"
              : `${Math.round((100 * found.weights[name]) / total)}%`,
          ];
        })}
      />
      <p className="note">
        The shares were set by hand (version {found.score_version}).
        Whether people would really come is not part of it. How many want an
        offer of yours stands beside that offer.
      </p>
    </section>
  );
}

function Weeks({ found }: Props) {
  return (
    <section>
      <h2>Week by week</h2>
      <p>{describeTrend(found)}</p>
      {found.weeks.length > 0 && (
        <>
          <p>
            This is about everything in “{found.need.category_label}”. It counts
            searches, requests and answers of each day, so somebody who comes
            back counts again.
          </p>
          <Table
            columns={["Week from", "Signs of demand"]}
            rows={found.weeks.map((week) => [
              describeDay(week.monday),
              describePeople(week.signs_at_least),
            ])}
          />
        </>
      )}
    </section>
  );
}

function Groups({ found }: Props) {
  if (found.related_groups.length === 0) {
    return null;
  }

  return (
    <section>
      <h2>Related wishes in people’s own words</h2>
      <p>A detail about the category. It does not change the score.</p>
      <Table
        columns={["What they have in common", "People"]}
        rows={found.related_groups.map((group) => [
          group.text,
          describePeople(group.people_at_least),
        ])}
      />
    </section>
  );
}

interface TableProps {
  columns: string[];
  rows: ReactNode[][];
}

// The first cell of a row names it. For the roles, see OpportunityList.
function Table({ columns, rows }: TableProps) {
  return (
    <table role="table" className="facts">
      <thead role="rowgroup">
        <tr role="row">
          {columns.map((name) => (
            <th key={name} role="columnheader" scope="col">
              {name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody role="rowgroup">
        {rows.map(([title, ...cells], row) => (
          <tr key={row} role="row">
            <th role="rowheader" scope="row">
              {title}
            </th>
            {cells.map((cell, index) => (
              <td
                key={columns[index + 1]}
                role="cell"
                data-label={columns[index + 1]}
              >
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
