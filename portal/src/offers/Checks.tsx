import type { ReactNode } from "react";
import { Link } from "react-router";

import type { CatalogPage, Need } from "../api";
import { useBusinessData } from "../BusinessData";
import { DayTicks, DayTrack, PriceScale } from "../charts/marks";
import {
  DAYS_OF,
  describeUsualHours,
  findUsualHours,
  WINDOWS,
} from "../day";
import { Icon } from "../Icon";
import { findOwnWeek, type Fit, fitHours, fitPrice } from "../own";
import { writePrice } from "../words";

/** A price in cents, null if it differs, undefined if it is no price. */
type TypedPrice = number | null | undefined;

interface Props {
  need: Need;
  opportunityId: string;
  price: TypedPrice;
  places: number;
}

/**
 * Whether an offer answers its need.
 *
 * It only warns, because what to offer is up to the business.
 */
export function Checks({ need, opportunityId, price, places }: Props) {
  const { needs, catalog } = useBusinessData();
  const missing = needs.opportunities.find(({ id }) => id === opportunityId)
    ?.people_at_least.not_found;

  return (
    <ul className="checks">
      <PriceCheck limit={need.max_price_cents} price={price} />
      {catalog !== null && <HoursCheck need={need} catalog={catalog} />}
      {places > 0 && missing != null && (
        <Check name="Places" fit={places > missing ? "unknown" : "yes"}>
          {places > missing
            ? `${places} may be more than you need. We know of ${missing} or more people who found nothing.`
            : `${places} for ${missing} or more people who found nothing.`}
        </Check>
      )}
    </ul>
  );
}

interface CheckProps {
  name: string;
  fit: Fit;
  picture?: ReactNode;
  children: ReactNode;
}

const ICONS = { yes: "ok", part: "ask", no: "no", unknown: "ask" } as const;

function Check({ name, fit, picture, children }: CheckProps) {
  return (
    <li className={fit === "yes" ? "is-fine" : undefined}>
      <Icon name={ICONS[fit]} />
      <div>
        <h3>{name}</h3>
        <p>{children}</p>
        {picture}
      </div>
    </li>
  );
}

interface PriceProps {
  limit: number | null;
  price: TypedPrice;
}

function PriceCheck({ limit, price }: PriceProps) {
  if (price === undefined) {
    return (
      <Check name="Price" fit="unknown">
        This is no price yet. Write it as 9 or 9.50.
      </Check>
    );
  }

  if (limit === null) {
    return null;
  }

  const most = `$${writePrice(limit)}`;
  const fit = fitPrice(price, limit);

  return (
    <Check
      name="Price"
      fit={fit}
      picture={<PriceScale limit={limit} own={price} />}
    >
      {price === null
        ? `People pay up to ${most}. Without a price they can’t tell if yours fits.`
        : fit === "yes"
          ? `${price === 0 ? "Free" : `$${writePrice(price)}`} is within the ${most} that people pay.`
          : `$${writePrice(price)} is $${writePrice(price - limit)} more than people pay.`}
    </Check>
  );
}

function HoursCheck({ need, catalog }: { need: Need; catalog: CatalogPage }) {
  const { business } = useBusinessData();

  if (need.time_window === null) {
    return null;
  }

  const week = findOwnWeek(catalog);
  const usual = week && findUsualHours(week, DAYS_OF[need.week_part]);
  const fit = fitHours(week, need);
  const path = `/${business.id}/catalog`;

  return (
    <Check
      name="Hours"
      fit={fit}
      picture={
        <>
          <DayTrack
            open={usual?.ranges ?? null}
            wanted={WINDOWS[need.time_window].hours}
          />
          <DayTicks />
        </>
      }
    >
      {usual === null ? (
        <>
          We don’t know if you are open then.{" "}
          <Link className="link" to={path}>
            Confirm your hours
          </Link>
        </>
      ) : (
        <>
          You are {usual.ranges.length > 0 && "open "}
          {describeUsualHours(usual)}.
          {fit !== "yes" && (
            <>
              {" "}
              Say in the text when you serve this, or{" "}
              <Link className="link" to={path}>
                change your hours
              </Link>
              .
            </>
          )}
        </>
      )}
    </Check>
  );
}
