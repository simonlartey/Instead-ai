import type { AtLeast, NeedThen } from "../api";
import { describeAtLeast, describeShortDay, lowerFirst } from "../words";

const HEIGHT = 132;
const EDGE = 10;
const LABEL_HEIGHT = 17;

const LINES = [
  { key: "asked_at_least", name: "Asked for it", kind: "is-asked" },
  { key: "not_found_at_least", name: "Found nothing", kind: "is-missing" },
  { key: "found_at_least", name: "Found something", kind: "is-found" },
] as const;

interface Props {
  before: NeedThen;
  after: NeedThen;
  smallest: number;
}

/** Two times four weeks, joined by a line for each count. */
export function Slope({ before, after, smallest }: Props) {
  // A group that is too small is somewhere below the smallest one.
  const read = (count: AtLeast) => count ?? smallest / 2;
  const most = Math.max(
    ...LINES.flatMap(({ key }) => [read(before[key]), read(after[key])]),
  );
  const place = (count: AtLeast) =>
    EDGE + (HEIGHT - 2 * EDGE) * (1 - read(count) / most);
  const left = spread(LINES.map(({ key }) => place(before[key])));
  const right = spread(LINES.map(({ key }) => place(after[key])));

  return (
    <figure className="slope">
      <div className="slope-before" aria-hidden="true">
        {LINES.map(({ key }, index) => (
          <span key={key} style={{ top: left[index] }}>
            {describeAtLeast(before[key], smallest)}
          </span>
        ))}
      </div>
      <svg
        viewBox={`0 0 100 ${HEIGHT}`}
        height={HEIGHT}
        preserveAspectRatio="none"
        role="img"
        aria-label={LINES.map(
          ({ key, name }) =>
            `${name}: ${describeAtLeast(before[key], smallest)} before, ` +
            `${describeAtLeast(after[key], smallest)} after`,
        ).join(". ")}
      >
        <path className="slope-edge" d={`M0 0V${HEIGHT}M100 0V${HEIGHT}`} />
        {LINES.map(({ key, kind }) => (
          <path
            key={key}
            className={kind}
            d={`M0 ${place(before[key])}L100 ${place(after[key])}`}
          />
        ))}
      </svg>
      <div className="slope-after" aria-hidden="true">
        {LINES.map(({ key, name }, index) => (
          <span key={key} style={{ top: right[index] }}>
            <b>{describeAtLeast(after[key], smallest)}</b> {lowerFirst(name)}
          </span>
        ))}
      </div>
      <span className="muted">
        Four weeks until {describeShortDay(before.last_day)}
      </span>
      <span className="muted">Until {describeShortDay(after.last_day)}</span>
    </figure>
  );
}

/** Move labels apart that would lie on each other, and keep them inside. */
function spread(places: number[]): number[] {
  const moved = [...places];
  const order = places
    .map((place, index) => ({ place, index }))
    .sort((a, b) => a.place - b.place);
  let above = -Infinity;

  for (const { place, index } of order) {
    above = Math.max(place, above + LABEL_HEIGHT);
    moved[index] = above;
  }

  const over = Math.max(0, above - (HEIGHT - EDGE / 2));

  return moved.map((place) => place - over);
}
