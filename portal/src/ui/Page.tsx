import { type ReactNode, useEffect, useRef } from "react";
import { Link, useLocation } from "react-router";

import { Icon } from "../Icon";
import { useIsNarrow } from "./useMedia";

interface Details {
  title: string;
  /** What to do with the thing in the details. */
  action?: ReactNode;
  children: ReactNode;
  /** Somebody opened them. Without this they only stand beside the list. */
  isOpen?: boolean;
  /** Where a narrow screen goes from the opened details. */
  back?: { to: string; label: string };
}

interface Props {
  title: string;
  /** Beside the title. */
  top?: ReactNode;
  children: ReactNode;
  details?: Details | undefined;
  className?: string;
}

/**
 * A page with a title and, if it has them, details in a second column.
 *
 * On a narrow screen, details that can be opened replace the page, and
 * others follow below it.
 */
export function Page({ title, top, children, details, className }: Props) {
  const isNarrow = useIsNarrow();
  const isOpened = isNarrow && details?.isOpen === true;
  const main = useRef<HTMLElement>(null);
  const { key, pathname } = useLocation();
  // Where the list was before the details replaced it.
  const scrolled = useRef(0);

  // A new page starts here, also for a keyboard or a screen reader. The first
  // one after loading does so by itself. Details beside a list don't count.
  const place = isOpened ? pathname : title;
  useEffect(() => {
    if (key !== "default") {
      main.current?.focus({ preventScroll: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- see above
  }, [place]);

  useEffect(() => {
    if (!isOpened && main.current !== null) {
      main.current.scrollTop = scrolled.current;
    }
  }, [isOpened]);

  const panel = details && (
    <>
      <header className="details-top">
        {isOpened && details.back && (
          <Link className="back" to={details.back.to}>
            <Icon name="back" />
            {details.back.label}
          </Link>
        )}
        <h2>{details.title}</h2>
        {details.action}
      </header>
      {details.children}
    </>
  );
  const heading = <title>{`${title} | Instead for business`}</title>;

  if (isOpened) {
    return (
      <div className="page has-details is-details">
        {heading}
        <main
          key={pathname}
          className="page-details"
          id="content"
          tabIndex={-1}
          ref={main}
        >
          <h1 className="sr-only">{title}</h1>
          {panel}
        </main>
      </div>
    );
  }

  // Details that can be opened wait for that on a narrow screen.
  const isBeside = panel !== undefined && !(isNarrow && details?.back);
  const names = [
    "page",
    className,
    isBeside && "has-details",
    isBeside && !details?.back && "is-stacked",
  ];

  return (
    <div className={names.filter(Boolean).join(" ")}>
      {heading}
      <header className="page-top">
        <h1>{title}</h1>
        {top}
      </header>
      <main
        className="page-main"
        id="content"
        tabIndex={-1}
        ref={main}
        onScroll={(event) => {
          scrolled.current = event.currentTarget.scrollTop;
        }}
      >
        {children}
      </main>
      {isBeside && (
        <aside className="page-details" aria-label="Details">
          {panel}
        </aside>
      )}
    </div>
  );
}

/** What a page shows before it has anything to show. */
export function Loading({ title }: { title: string }) {
  return (
    <Page title={title}>
      <p className="sr-only" role="status">
        Loading…
      </p>
      {[0, 1].map((pane) => (
        <div key={pane} className="pane skeleton" aria-hidden="true">
          {[0, 1, 2, 3, 4, 5].map((line) => (
            <span key={line} />
          ))}
        </div>
      ))}
    </Page>
  );
}
