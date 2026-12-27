import { useEffect, useRef } from "react";
import { Outlet, useLocation, useOutletContext } from "react-router";

/** Holds the pages that bring no frame of their own yet. */
export function PreviousPage() {
  const main = useRef<HTMLElement>(null);
  const data = useOutletContext();
  const { key, pathname } = useLocation();

  // A new page starts at its top, also for a keyboard or screen reader.
  useEffect(() => {
    if (main.current !== null && key !== "default") {
      main.current.scrollTop = 0;
      main.current.focus({ preventScroll: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- another filter is no new page
  }, [pathname]);

  return (
    <main className="page-main previous" id="content" tabIndex={-1} ref={main}>
      <div>
        <Outlet context={data} />
      </div>
    </main>
  );
}
