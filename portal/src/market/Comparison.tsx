import type { CatalogHours, Need } from "../api";
import {
  DayTicks,
  DayTrack,
  PriceScale,
  Verdict,
} from "../charts/marks";
import {
  DAYS_OF,
  describeRange,
  describeUsualHours,
  findUsualHours,
  WINDOWS,
} from "../day";
import { type Fit, fitHours, fitPrice, type OwnItem } from "../own";
import { writePrice } from "../words";

interface Props {
  need: Need;
  own: OwnItem;
}

/** What people look for, drawn beside what this business has. */
export function Comparison({ need, own: { offer, location } }: Props) {
  const { max_price_cents: limit, time_window: window } = need;
  const price = offer.price_cents;

  if (limit === null && window === null && need.needs.length === 0) {
    return (
      <p className="soft">You sell this. People named no price and no time.</p>
    );
  }

  return (
    <>
      <div className="comparison">
        {limit !== null && (
          <div>
            <div className="between">
              <h3>Price</h3>
              <PriceVerdict limit={limit} price={price} />
            </div>
            <p className="muted">
              They pay <b>up to ${writePrice(limit)}</b>.{" "}
              {price === null ? (
                "Your catalog has no price for it."
              ) : (
                <>
                  You start at <b>${writePrice(price)}</b>.
                </>
              )}
            </p>
            <PriceScale limit={limit} own={price} />
          </div>
        )}
        {window !== null && <Hours need={need} hours={location.hours} />}
        {need.needs.length > 0 && (
          <div>
            <h3>What it needs</h3>
            <ul className="answers">
              {need.needs.map((name, index) => {
                const fit: Fit = offer.needs_met.includes(name)
                  ? "yes"
                  : offer.needs_not_met.includes(name)
                    ? "no"
                    : "unknown";

                return (
                  <li key={name} className="between">
                    {need.need_labels[index] ?? name}
                    <Verdict fit={fit}>{NEED_ANSWERS[fit]}</Verdict>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </div>
      <div className="key">
        <span>
          <i className="wanted" />
          What they look for
        </span>
        <span>
          <i className="open-hours" />
          What you have
        </span>
      </div>
    </>
  );
}

const NEED_ANSWERS: Record<Fit, string> = {
  yes: "You have it",
  part: "In part",
  no: "You don’t have it",
  unknown: "Not answered",
};

function PriceVerdict({ limit, price }: { limit: number; price: number | null }) {
  const fit = fitPrice(price, limit);

  return (
    <Verdict fit={fit}>
      {fit === "yes"
        ? "Fits"
        : fit === "unknown"
          ? "Not known"
          : `$${writePrice((price ?? 0) - limit)} too high`}
    </Verdict>
  );
}

const HOURS_ANSWERS: Record<Fit, string> = {
  yes: "Fits",
  part: "Open for part of it",
  no: "Closed then",
  unknown: "Not known",
};

function Hours({ need, hours }: { need: Need; hours: CatalogHours }) {
  if (need.time_window === null) {
    return null;
  }

  const wanted = WINDOWS[need.time_window].hours;
  const week = hours.is_known ? hours.week : null;
  const usual = week && findUsualHours(week, DAYS_OF[need.week_part]);
  const fit = fitHours(week, need);
  const isClosed = usual?.ranges.length === 0;

  return (
    <div>
      <div className="between">
        <h3>Hours</h3>
        <Verdict fit={fit}>{HOURS_ANSWERS[fit]}</Verdict>
      </div>
      <p className="muted">
        They look <b>{describeRange(wanted)}</b>.{" "}
        {usual === null ? (
          "Your hours are missing or too old to count."
        ) : (
          <>
            You {isClosed ? "are" : "open"} <b>{describeUsualHours(usual)}</b>.
          </>
        )}
      </p>
      <DayTrack open={usual?.ranges ?? null} wanted={wanted} />
      <DayTicks />
    </div>
  );
}
