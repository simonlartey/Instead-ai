import type { ReactNode } from "react";

interface Props {
  title?: string;
  /** One sentence about the numbers in it. */
  about?: ReactNode;
  /** The title says what the numbers mean, in larger letters. */
  isLead?: boolean;
  /** At the end of the first line. */
  action?: ReactNode;
  foot?: ReactNode;
  className?: string;
  children: ReactNode;
}

/** One part of a page. */
export function Pane(props: Props) {
  const { title, about, isLead, action, foot, className, children } = props;

  return (
    <section className={className ? `pane ${className}` : "pane"}>
      {(title !== undefined || action !== undefined) && (
        <header className="pane-top">
          {title !== undefined && (
            <div>
              <h2 className={isLead ? "lead" : undefined}>{title}</h2>
              {about !== undefined && <p className="muted">{about}</p>}
            </div>
          )}
          {action}
        </header>
      )}
      {children}
      {foot !== undefined && <footer className="pane-foot">{foot}</footer>}
    </section>
  );
}
