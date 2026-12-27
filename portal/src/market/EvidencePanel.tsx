import { type ReactNode, useCallback } from "react";
import { Link } from "react-router";

import {
  type CheckedOffer,
  type Evidence,
  type EvidencePage,
  type LimitedOffer,
  loadEvidence,
  type Need,
  type Opportunity,
} from "../api";
import { useBusinessData } from "../BusinessData";
import { Certainty, Change, PeopleBar, Verdict } from "../charts/marks";
import { WeekBars } from "../charts/WeekBars";
import {
  describeDistance,
  describeFit,
  describeProblems,
  describeSupply,
  describeTrend,
  DOUBTS,
  PARTS,
} from "../evidence";
import { NAMES_OF_STATES } from "../offers/describe";
import { type Fit, findOwnItem } from "../own";
import { Problem } from "../Problem";
import { Fold } from "../ui/Fold";
import { useLoad } from "../useLoad";
import { describeAtLeast, describeDay, lowerFirst } from "../words";
import { Comparison } from "./Comparison";
import { findGroup, nameNeed, WEEK_PARTS } from "./needs";

// The rest is on the page of the offers.
const MOST_OFFERS = 4;

function isOver({ state }: LimitedOffer): boolean {
  return state === "ended" || state === "cancelled";
}

interface Props {
  found: Opportunity;
  link: (id: string) => string;
}

/** What a need rests on, and how this business compares with it. */
export function EvidencePanel({ found, link }: Props) {
  const { business, needs, offers } = useBusinessData();
  const businessId = String(business.id);
  const load = useCallback(
    (signal: AbortSignal) => loadEvidence(businessId, found.id, signal),
    [businessId, found.id],
  );
  const [loaded, retry] = useLoad(load);
  const { need } = found;
  const days = findGroup(needs.opportunities, found);
  const own = (offers?.offers ?? [])
    .filter(({ opportunity_id: id }) => id === found.id)
    .sort((a, b) => Number(isOver(a)) - Number(isOver(b)));

  return (
    <>
      <section className="section first">
        <h3 className="lead">{nameNeed(need)}</h3>
        <p className="muted">
          {[
            WEEK_PARTS[need.week_part],
            lowerFirst(need.time_window_label),
            lowerFirst(need.price_label),
            ...need.need_labels,
          ]
            .filter((part) => part !== null)
            .join(", ")}
        </p>
        {days.length > 1 && (
          <nav className="choices" aria-label="Days">
            {days.map((item) => (
              <Link
                key={item.id}
                to={link(item.id)}
                aria-current={item.id === found.id || undefined}
              >
                {WEEK_PARTS[item.need.week_part]}
              </Link>
            ))}
          </nav>
        )}
      </section>
      <People found={found} smallest={needs.community.minimum_group_size} />
      <Beside need={need} />
      {own.length > 0 && (
        <section className="section">
          <h2>Your offers for it</h2>
          <ul className="facts">
            {own.slice(0, MOST_OFFERS).map((offer) => (
              <li key={offer.id} className="between">
                <Link
                  className="link"
                  to={`/${business.id}/offers/${offer.id}`}
                >
                  {offer.title}
                </Link>
                <span className="muted">
                  {NAMES_OF_STATES[offer.state]}
                </span>
              </li>
            ))}
          </ul>
          {own.length > MOST_OFFERS && (
            <p className="caption">
              <Link className="link" to={`/${business.id}/offers`}>
                See all {own.length}
              </Link>
            </p>
          )}
        </section>
      )}
      {loaded.state === "loading" && (
        <p className="section muted" role="status">
          Loading what this rests on…
        </p>
      )}
      {loaded.state === "failed" && (
        <div className="section">
          <Problem error={loaded.error} retry={retry} />
        </div>
      )}
      {loaded.state === "ready" && <Background page={loaded.value} />}
    </>
  );
}

function People({ found, smallest }: { found: Opportunity; smallest: number }) {
  const { people_at_least: people } = found;
  const rows = [
    { name: "Asked for it", count: people.asked },
    { name: "Wrote about it", count: people.wrote, isExtra: true },
    { name: "Searched for it", count: people.searched },
    { name: "Found something", count: people.found, isExtra: true },
    { name: "Found nothing", count: people.not_found, isMissing: true },
  ].filter(({ count, isExtra }) => count !== null || !isExtra);
  const most = Math.max(smallest, ...rows.map(({ count }) => count ?? 0));

  return (
    <section className="section">
      <h2>People in the last four weeks</h2>
      <dl className="measures">
        {rows.map(({ name, count, isMissing = false }) => (
          <div key={name} className={isMissing ? "gold" : undefined}>
            <dt>{name}</dt>
            <dd>
              <PeopleBar
                count={count ?? 0}
                most={most}
                step={smallest}
                isMissing={isMissing}
              />
            </dd>
            <dd>
              <b>{describeAtLeast(count, smallest)}</b>
            </dd>
          </div>
        ))}
      </dl>
      <p className="caption muted">
        Each segment is {smallest} people, and smaller groups are never shown.
        One person can be in more than one row.
      </p>
    </section>
  );
}

function Beside({ need }: { need: Need }) {
  const { business, catalog } = useBusinessData();

  if (catalog === null) {
    return null;
  }

  const own = findOwnItem(catalog, need.category);
  const link = `/${business.id}/catalog`;

  return (
    <section className="section">
      <h2>Your business beside this need</h2>
      {own === undefined ? (
        <p className="muted">
          You don’t list {lowerFirst(need.category_label)}. You can still write
          an offer, or{" "}
          <Link className="link" to={link}>
            add it to your catalog
          </Link>{" "}
          so that we can compare.
        </p>
      ) : (
        <>
          {!own.offer.is_known && (
            <p className="notice">
              You confirmed this too long ago, so it does not count.{" "}
              <Link className="link" to={link}>
                Confirm it
              </Link>
            </p>
          )}
          <Comparison need={need} own={own} />
        </>
      )}
    </section>
  );
}

/** The parts that only the evidence has. */
function Background({ page }: { page: EvidencePage }) {
  const { opportunity: found, community } = page;
  const smallest = community.minimum_group_size;
  const { need, supply, weeks } = found;

  return (
    <>
      <section className="section">
        <h2>Nearby shops we checked</h2>
        <p className="muted">
          {describeSupply(found)} There may be shops that we don’t know.
        </p>
        {supply.checked.length > 0 && (
          <ul className="facts shops">
            {supply.checked.map((offer, index) => (
              <Shop key={index} offer={offer} need={need} />
            ))}
          </ul>
        )}
      </section>
      <section className="section">
        <div className="between">
          <h2>Demand for {lowerFirst(need.category_label)}</h2>
          <Change trend={found.trend} />
        </div>
        {weeks.length > 0 && (
          <WeekBars
            name="Signs of demand"
            mondays={weeks.map(({ monday }) => monday)}
            values={weeks.map((week) => week.signs_at_least)}
            smallest={smallest}
          />
        )}
        <p className="caption muted">
          Searches, requests and answers in the whole category. Somebody who
          comes back counts again. {describeTrend(found)}
        </p>
      </section>
      {found.related_groups.length > 0 && (
        <section className="section">
          <h2>In people’s own words</h2>
          <ul className="facts">
            {found.related_groups.map((group) => (
              <li key={group.text} className="between">
                {group.text}
                <b>{describeAtLeast(group.people_at_least, smallest)}</b>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section className="section">
        <div className="between">
          <h2>How sure we are</h2>
          <Certainty level={found.sureness} />
        </div>
        {found.doubts.length === 0 ? (
          <p className="soft">We found no reason to doubt it.</p>
        ) : (
          <ul className="notes">
            {found.doubts.map((doubt) => (
              <li key={doubt}>{DOUBTS[doubt]}</li>
            ))}
          </ul>
        )}
      </section>
      <Score found={found} />
    </>
  );
}

function findFit({ fits }: CheckedOffer): Fit {
  const answers = Object.values(fits);

  return answers.every((answer) => answer === "yes")
    ? "yes"
    : answers.includes("yes")
      ? "part"
      : answers.includes("unknown")
        ? "unknown"
        : "no";
}

function Shop({ offer, need }: { offer: CheckedOffer; need: Need }) {
  const problems = describeProblems(offer, need);

  return (
    <li>
      <div className="between">
        <strong>
          {offer.business ?? "An offer that is gone"}
          {offer.is_yours && " (you)"}
        </strong>
        <Verdict fit={findFit(offer)}>{describeFit(offer)}</Verdict>
      </div>
      <p className="muted">
        {[...problems, describeDistance(offer.distance_meters)].join(". ")}.
        {offer.confirmed_on
          ? ` Confirmed ${describeDay(offer.confirmed_on)}.`
          : " Never confirmed."}
      </p>
    </li>
  );
}

const NAMES = ["demand", "unmet", "trend"] as const;

function Score({ found }: { found: Evidence }) {
  const total = NAMES.filter((name) => found.parts[name] !== null).reduce(
    (sum, name) => sum + found.weights[name],
    0,
  );

  return (
    <Fold title="Score" value={`${found.score} of 100`}>
      <p className="muted">
        It only sorts the needs. It is not a forecast of sales or customers.
      </p>
      <dl className="measures">
        {NAMES.map((name) => {
          const points = found.parts[name];
          const [title, about] = PARTS[name];

          return (
            <ScoreRow key={name} title={title} points={points}>
              {about}.{" "}
              {points === null
                ? "Left out."
                : `${Math.round((100 * found.weights[name]) / total)}% of the score.`}
            </ScoreRow>
          );
        })}
      </dl>
      <p className="caption muted">
        The shares were set by hand (version {found.score_version}).
      </p>
    </Fold>
  );
}

interface ScoreRowProps {
  title: string;
  points: number | null;
  children: ReactNode;
}

function ScoreRow({ title, points, children }: ScoreRowProps) {
  return (
    <div>
      <dt>{title}</dt>
      <dd className="meter" aria-hidden="true">
        <i style={{ width: `${points ?? 0}%` }} />
      </dd>
      <dd>
        <b>{points ?? "–"}</b>
        {points === null && <span className="sr-only">Not enough data</span>}
      </dd>
      <dd className="muted">{children}</dd>
    </div>
  );
}

