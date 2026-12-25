import { useState } from "react";

import { type CatalogLocation, changeHours } from "./api";
import { HoursForm } from "./HoursForm";
import { SaveProblem } from "./SaveProblem";
import { useSave } from "./useSave";
import {
  describeDay,
  describeMoment,
  describeSpans,
  WEEKDAYS,
} from "./words";

interface Props {
  businessId: string;
  location: CatalogLocation;
  today: string;
  finish: (message: string) => void;
  reload: () => void;
}

export function Hours(props: Props) {
  const { businessId, location, today, finish, reload } = props;
  const { hours } = location;
  const [isOpen, setIsOpen] = useState(false);
  const [save, isSaving, error] = useSave();
  // Without a day, nobody has said anything yet.
  const isEmpty = hours.confirmed_at === null;

  if (isOpen) {
    return (
      <div className="card">
        <HoursForm
          businessId={businessId}
          location={location}
          today={today}
          cancel={() => {
            setIsOpen(false);
          }}
          reload={() => {
            setIsOpen(false);
            reload();
          }}
          done={() => {
            setIsOpen(false);
            finish("The opening hours were saved.");
          }}
        />
      </div>
    );
  }

  return (
    <div className="card">
      {isEmpty ? (
        <p>
          Nothing is known about when you are open, so nobody can tell if you
          fit a time that people ask for.
        </p>
      ) : (
        <>
          {!hours.is_known && (
            <p className="old">
              <strong>This is too old to count.</strong> Is it still right?
            </p>
          )}
          <dl>
            {WEEKDAYS.map((name, weekday) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{describeSpans(hours.week[weekday] ?? null)}</dd>
              </div>
            ))}
            {hours.days.map(({ day, hours: spans }) => (
              <div key={day}>
                <dt>{describeDay(day)}</dt>
                <dd>{describeSpans(spans)}</dd>
              </div>
            ))}
            <div>
              <dt>Confirmed</dt>
              <dd>{describeMoment(hours.confirmed_at)}</dd>
            </div>
          </dl>
        </>
      )}
      <SaveProblem error={error} reload={reload} />
      <div className="actions">
        {!isEmpty && !hours.is_known && (
          <button
            type="button"
            disabled={isSaving}
            onClick={() => {
              save(
                () => changeHours(businessId, location, hours),
                () => {
                  finish("The opening hours were confirmed.");
                },
              );
            }}
          >
            Yes, these hours are right
          </button>
        )}
        <button
          type="button"
          onClick={() => {
            setIsOpen(true);
          }}
        >
          {isEmpty ? "Add opening hours" : "Change opening hours"}
        </button>
      </div>
    </div>
  );
}
