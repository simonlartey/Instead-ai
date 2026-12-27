const STEPS = [5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2500, 5000];

/** Round numbers from 0 to at least the largest value, about `count`. */
export function listTicks(largest: number, count: number): number[] {
  const step =
    STEPS.find((item) => largest / item <= count) ??
    Math.ceil(largest / count / 1000) * 1000;
  const ticks = [0];

  while ((ticks.at(-1) ?? 0) < largest) {
    ticks.push(ticks.length * step);
  }

  return ticks;
}
