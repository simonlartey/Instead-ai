import { describeShortDay } from "../words";

/** Where the numbers are from, and how new they are. */
export function Until({ place, day }: { place: string; day: string | null }) {
  return (
    <span className="aside muted">
      {place}
      {day && `, until ${describeShortDay(day)}`}
    </span>
  );
}
