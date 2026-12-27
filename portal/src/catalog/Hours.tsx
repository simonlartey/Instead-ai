import { Link } from "react-router";

import {
  type CatalogLocation,
  changeHours,
  type Opportunity,
} from "../api";
import { useBusinessData } from "../BusinessData";
import { DayTicks, DayTrack } from "../charts/marks";
import { DAYS_OF, findOpenHours, WINDOWS } from "../day";
import { countMissing } from "../market/needs";
import { Pane } from "../ui/Pane";
import {
  describeDay,
  describeMoment,
  describeSpans,
  lowerFirst,
  WEEKDAYS,
} from "../words";
import { Confirm } from "./Confirm";

interface Props {
  title: string;
  location: CatalogLocation;
  /** Its time is drawn on the days when people miss it. */
  missed: Opportunity | undefined;
}

export function Hours({ title, location, missed }: Props) {
  const { business } = useBusinessData();
  const { hours } = location;
  const { need } = missed ?? {};
  const wanted = need?.time_window ? WINDOWS[need.time_window].hours : undefined;
  // Without a day, nobody has said anything yet.
  const isEmpty = hours.confirmed_at === null;

  return (
    <Pane
      title={title}
      about={
        need && wanted && !isEmpty
          ? `Beside the time when people miss ${lowerFirst(need.category_label)}`
          : undefined
      }
      action={
        <Link
          className="button small"
          to={`/${business.id}/catalog/hours/${location.id}`}
        >
          {isEmpty ? "Add hours" : "Edit hours"}
        </Link>
      }
    >
      {isEmpty ? (
        <p className="pane-body soft">
          Nothing is known about when you are open, so nobody can tell if you
          fit a time that people ask for.
        </p>
      ) : (
        <>
          {!hours.is_known && (
            <Confirm
              key={hours.version}
              answer="Yes, these hours are right"
              send={() => changeHours(String(business.id), location, hours)}
              done="The opening hours were confirmed."
            />
          )}
          <div className="week">
            <div className="week-day is-heading">
              <span />
              <DayTicks />
              <span />
            </div>
            <dl>
              {WEEKDAYS.map((name, weekday) => (
                <div key={name} className="week-day">
                  <dt>{name}</dt>
                  <dd>
                    <DayTrack
                      open={findOpenHours(hours.week, weekday)}
                      wanted={
                        need && DAYS_OF[need.week_part].includes(weekday)
                          ? wanted
                          : undefined
                      }
                    />
                    <span>{describeSpans(hours.week[weekday] ?? null)}</span>
                  </dd>
                </div>
              ))}
              {hours.days.map(({ day, hours: spans }) => (
                <div key={day} className="week-day is-special">
                  <dt>{describeDay(day)}</dt>
                  <dd>
                    <span>{describeSpans(spans)}</span>
                  </dd>
                </div>
              ))}
            </dl>
          </div>
          <div className="pane-foot">
            <div className="key">
              <span>
                <i className="open-hours" />
                You are open
              </span>
              {missed && wanted && (
                <span>
                  <i className="wanted" />
                  {countMissing(missed)}+ people found nothing
                </span>
              )}
            </div>
            <span className="muted">
              Confirmed {describeMoment(hours.confirmed_at)}
            </span>
          </div>
        </>
      )}
    </Pane>
  );
}
