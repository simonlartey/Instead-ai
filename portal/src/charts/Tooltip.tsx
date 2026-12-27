import { useLayoutEffect, useRef } from "react";

interface Row {
  name: string;
  value: string;
  isMain?: boolean;
}

interface Props {
  title: string;
  rows: Row[];
  /** Where it points to, and the width that it has to stay in. */
  x: number;
  width: number;
}

/** The numbers of one column. It moves to the side where there is room. */
export function Tooltip({ title, rows, x, width }: Props) {
  const box = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const element = box.current;

    if (element !== null) {
      const own = element.offsetWidth;
      const left = x + own + 16 > width ? x - own - 14 : x + 14;
      element.style.left = `${Math.max(0, left)}px`;
    }
  }, [x, width]);

  return (
    <div className="tooltip" role="status" ref={box}>
      <strong>{title}</strong>
      {rows.map(({ name, value, isMain }) => (
        <span key={name} className={isMain ? "is-main" : undefined}>
          <span>{name}</span>
          <b>{value}</b>
        </span>
      ))}
    </div>
  );
}
