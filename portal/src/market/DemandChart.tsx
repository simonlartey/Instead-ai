import type { CategoryDemand, DemandPage } from "../api";
import { Change } from "../charts/marks";
import { LineChart } from "../charts/LineChart";
import { describeAtLeast, shorten } from "../words";

interface Props {
  demand: DemandPage;
  chosen: string;
  hinted?: string | undefined;
  height: number;
}

export function DemandChart({ demand, chosen, hinted, height }: Props) {
  return (
    <LineChart
      mondays={demand.mondays}
      series={demand.categories.map((category) => ({
        id: category.category,
        name: category.category_label,
        shortName: shorten(category.category_label),
        values: category.signs_at_least,
      }))}
      chosen={chosen}
      hinted={hinted}
      smallest={demand.community.minimum_group_size}
      height={height}
    />
  );
}

/** The newest number of a category, as large as it gets. */
export function LastWeek({
  category,
  smallest,
}: {
  category: CategoryDemand;
  smallest: number;
}) {
  return (
    <div className="last-week">
      <b>{describeAtLeast(category.signs_at_least.at(-1) ?? null, smallest)}</b>
      <p>
        {category.category_label}, last week
        <Change trend={category.trend} />
      </p>
    </div>
  );
}

/** Eight weeks in the size of a word. */
export function MiniBars({ values }: { values: (number | null)[] }) {
  const most = Math.max(1, ...values.map((value) => value ?? 0));

  return (
    <span className="mini-bars" aria-hidden="true">
      {values.map((value, index) => (
        <i key={index} style={{ height: `${(100 * (value ?? 0)) / most}%` }} />
      ))}
    </span>
  );
}
