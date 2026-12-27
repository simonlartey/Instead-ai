import type { ReactNode } from "react";

import { Icon } from "../Icon";

interface Props {
  title: string;
  /** The answer in short, which is enough for most people. */
  value: string;
  children: ReactNode;
}

/** Something that few people need, closed at first. */
export function Fold({ title, value, children }: Props) {
  return (
    <details className="fold">
      <summary>
        <span>{title}</span>
        <span className="muted">{value}</span>
        <Icon name="down" />
      </summary>
      <div>{children}</div>
    </details>
  );
}
