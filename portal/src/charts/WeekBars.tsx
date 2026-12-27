import type { AtLeast } from "../api";
import { describeAtLeast, describeShortDay } from "../words";
import { listTicks } from "./scale";
import { Tooltip } from "./Tooltip";
import { useReadout } from "./useReadout";
import { useWidth } from "./useWidth";

const LEFT = 36;
const TOP = 10;
const BOTTOM = 24;
const WIDEST_BAR = 34;
const ROUND = 3;
// The trend compares the last week with the three before it.
const COMPARED = 3;

interface Props {
  /** What the numbers are about. */
  name: string;
  mondays: string[];
  values: AtLeast[];
  smallest: number;
  height?: number;
}

/** Whole weeks beside each other, the newest in white. */
export function WeekBars(props: Props) {
  const { name, mondays, values, smallest, height = 160 } = props;
  const [measure, width] = useWidth();
  const slot = (width - LEFT) / Math.max(values.length, 1);
  const { column, handlers } = useReadout(values.length, (x) =>
    Math.floor((x - LEFT) / slot),
  );
  const ticks = listTicks(Math.max(0, ...values.map((value) => value ?? 0)), 3);
  const top = ticks.at(-1) ?? 1;
  const base = height - BOTTOM;
  const place = (value: number) => TOP + (base - TOP) * (1 - value / top);
  const middle = (index: number) => LEFT + slot * (index + 0.5);
  const bar = Math.min(WIDEST_BAR, slot - 6);
  const last = values.length - 1;
  // As many days as have room below.
  const each = Math.ceil(56 / slot);

  function describe(index: number): string {
    return describeAtLeast(values[index] ?? null, smallest);
  }

  return (
    <div className="chart" ref={measure} style={{ height }}>
      {width > 0 && (
        <svg
          width={width}
          height={height}
          tabIndex={0}
          role="img"
          aria-label={`${name}. ${mondays
            .map((day, i) => `Week from ${describeShortDay(day)}: ${describe(i)}`)
            .join(". ")}. The arrow keys read each week.`}
          {...handlers}
        >
          {ticks.map((tick) => (
            <g key={tick} className={tick === 0 ? "grid is-base" : "grid"}>
              <line x1={LEFT} x2={width} y1={place(tick)} y2={place(tick)} />
              <text x={LEFT - 9} y={place(tick) + 4} textAnchor="end">
                {tick}
              </text>
            </g>
          ))}
          {column !== undefined && (
            <rect
              className="read"
              x={LEFT + column * slot}
              y={TOP}
              width={slot}
              height={base - TOP}
            />
          )}
          {values.map((value, index) =>
            value === null ? null : (
              <path
                key={mondays[index]}
                className={
                  index === last
                    ? "bar is-last"
                    : index >= last - COMPARED
                      ? "bar is-compared"
                      : "bar"
                }
                d={
                  `M${middle(index) - bar / 2} ${base}V${place(value) + ROUND}` +
                  `q0-${ROUND} ${ROUND}-${ROUND}h${bar - 2 * ROUND}` +
                  `q${ROUND} 0 ${ROUND} ${ROUND}V${base}Z`
                }
              />
            ),
          )}
          {mondays.map(
            (day, index) =>
              (last - index) % each === 0 && (
                <text
                  key={day}
                  x={middle(index)}
                  y={height - 4}
                  textAnchor="middle"
                >
                  {describeShortDay(day)}
                </text>
              ),
          )}
        </svg>
      )}
      {column !== undefined && (
        <Tooltip
          title={`Week from ${describeShortDay(mondays[column] ?? "")}`}
          rows={[{ name, value: describe(column), isMain: true }]}
          x={middle(column)}
          width={width}
        />
      )}
    </div>
  );
}
