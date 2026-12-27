import type { AtLeast } from "../api";
import { describeAtLeast, describeShortDay } from "../words";
import { listTicks } from "./scale";
import { Tooltip } from "./Tooltip";
import { useReadout } from "./useReadout";
import { useWidth } from "./useWidth";

const LEFT = 36;
const TOP = 10;
const BOTTOM = 24;
// Room for the first and last point.
const INSET = 6;
// From this width on, each line has its name at its end.
const NAMED_FROM = 560;
const NAMES = 104;
const NAME_HEIGHT = 15;

export interface Series {
  id: string;
  name: string;
  /** For the end of the line. */
  shortName: string;
  values: AtLeast[];
}

interface Props {
  mondays: string[];
  series: Series[];
  /** The line that the page is about now. */
  chosen: string;
  /** Another line that somebody points at outside of the chart. */
  hinted?: string | undefined;
  smallest: number;
  height: number;
}

/** Weeks of several categories. One is in white, and the others are behind. */
export function LineChart(props: Props) {
  const { mondays, series, chosen, hinted, smallest, height } = props;
  const [measure, width] = useWidth();
  const last = mondays.length - 1;
  const hasNames = width >= NAMED_FROM;
  const right = hasNames ? NAMES : 10;
  const step = (width - LEFT - right - 2 * INSET) / Math.max(last, 1);
  const { column, handlers } = useReadout(mondays.length, (x) =>
    Math.round((x - LEFT - INSET) / step),
  );
  const most = Math.max(
    ...series.flatMap(({ values }) => values.map((value) => value ?? 0)),
  );
  const ticks = listTicks(most, 4);
  const top = ticks.at(-1) || 1;
  const base = height - BOTTOM;
  const placeX = (index: number) => LEFT + INSET + index * step;
  const placeY = (value: AtLeast) =>
    TOP + (base - TOP) * (1 - (value ?? 0) / top);
  const main = series.find(({ id }) => id === chosen);
  const others = series.filter(({ id }) => id !== chosen);
  const each = Math.max(1, Math.ceil(58 / step));

  const line = (values: AtLeast[]) =>
    values
      .map(
        (value, index) =>
          `${index === 0 ? "M" : "L"}${placeX(index)} ${placeY(value)}`,
      )
      .join("");

  return (
    <div className="chart" ref={measure} style={{ height }}>
      {width > 0 && (
        <svg
          width={width}
          height={height}
          tabIndex={0}
          role="img"
          aria-label={`${main?.name ?? ""}. ${mondays
            .map(
              (day, index) =>
                `Week from ${describeShortDay(day)}: ` +
                describeAtLeast(main?.values[index] ?? null, smallest),
            )
            .join(". ")}. The arrow keys read all categories of each week.`}
          {...handlers}
        >
          {ticks.map((tick) => (
            <g key={tick} className={tick === 0 ? "grid is-base" : "grid"}>
              <line
                x1={LEFT}
                x2={width - (hasNames ? right - 10 : 0)}
                y1={placeY(tick)}
                y2={placeY(tick)}
              />
              <text x={LEFT - 9} y={placeY(tick) + 4} textAnchor="end">
                {tick}
              </text>
            </g>
          ))}
          {mondays.map(
            (day, index) =>
              (last - index) % each === 0 && (
                <text
                  key={day}
                  x={placeX(index)}
                  y={height - 4}
                  textAnchor={
                    hasNames || index !== last || last === 0 ? "middle" : "end"
                  }
                >
                  {describeShortDay(day)}
                </text>
              ),
          )}
          {others.map(({ id, values }) => (
            <path
              key={id}
              className={id === hinted ? "line is-hinted" : "line"}
              d={line(values)}
            />
          ))}
          {main && (
            <>
              <path
                className="area"
                d={`${line(main.values)}V${base}H${placeX(0)}Z`}
              />
              <path className="line is-chosen" d={line(main.values)} />
              <circle
                className="dot is-chosen"
                cx={placeX(last)}
                cy={placeY(main.values[last] ?? null)}
                r={4.5}
              />
            </>
          )}
          {hasNames &&
            placeNames(series, (value) => placeY(value)).map(
              ({ id, name, y }) => (
                <text
                  key={id}
                  className={id === chosen ? "is-chosen" : undefined}
                  x={placeX(last) + 14}
                  y={y}
                >
                  {name}
                </text>
              ),
            )}
          {column !== undefined && (
            <>
              <line
                className="cursor"
                x1={placeX(column)}
                x2={placeX(column)}
                y1={TOP}
                y2={base}
              />
              {series.map(({ id, values }) => (
                <circle
                  key={id}
                  className={id === chosen ? "dot is-chosen" : "dot"}
                  cx={placeX(column)}
                  cy={placeY(values[column] ?? null)}
                  r={id === chosen ? 5 : 3}
                />
              ))}
            </>
          )}
        </svg>
      )}
      {column !== undefined && (
        <Tooltip
          title={`Week from ${describeShortDay(mondays[column] ?? "")}`}
          rows={[...series]
            .sort((a, b) => (b.values[column] ?? 0) - (a.values[column] ?? 0))
            .map(({ id, name, values }) => ({
              name,
              value: describeAtLeast(values[column] ?? null, smallest),
              isMain: id === chosen,
            }))}
          x={placeX(column)}
          width={width}
        />
      )}
    </div>
  );
}

/** The names at the ends of the lines, moved up where they would overlap. */
function placeNames(series: Series[], place: (value: AtLeast) => number) {
  let below = Infinity;

  return series
    .map(({ id, shortName, values }) => ({
      id,
      name: shortName,
      y: place(values.at(-1) ?? null) + 4,
    }))
    .sort((a, b) => b.y - a.y)
    .map((label) => {
      below = Math.min(label.y, below - NAME_HEIGHT);

      return { ...label, y: below };
    });
}
