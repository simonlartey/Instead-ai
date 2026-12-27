import { type KeyboardEvent, type PointerEvent, useState } from "react";

const STEPS: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1 };

/**
 * Which column of a chart is read, with a pointer or with the arrow keys.
 *
 * `find` turns a distance from the left edge into a column.
 */
export function useReadout(columns: number, find: (x: number) => number) {
  const [column, setColumn] = useState<number>();
  const last = columns - 1;

  function read(next: number) {
    setColumn(Math.min(Math.max(next, 0), last));
  }

  function point(event: PointerEvent<SVGSVGElement>) {
    read(find(event.clientX - event.currentTarget.getBoundingClientRect().left));
  }

  return {
    column: column !== undefined && column <= last ? column : undefined,
    handlers: {
      onPointerDown: point,
      onPointerMove: point,
      onPointerLeave: () => {
        setColumn(undefined);
      },
      onBlur: () => {
        setColumn(undefined);
      },
      onKeyDown: (event: KeyboardEvent<SVGSVGElement>) => {
        const step = STEPS[event.key];

        if (step !== undefined) {
          event.preventDefault();
          read(column === undefined ? last : column + step);
        } else if (event.key === "Escape") {
          setColumn(undefined);
        }
      },
    },
  };
}
