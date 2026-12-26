import { useEffect, useRef, useState } from "react";
import { Outlet, useLocation, useParams } from "react-router";

import { type Me, type MyBusiness, rememberBusiness } from "./api";
import { Icon } from "./Icon";
import { Brand, Sidebar } from "./Sidebar";

interface Props {
  account: Me["account"];
  businesses: MyBusiness[];
}

export function Layout({ account, businesses }: Props) {
  const { businessId } = useParams();
  const { pathname } = useLocation();
  const main = useRef<HTMLElement>(null);
  const sidebar = useRef<HTMLDivElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const shown = useRef(pathname);
  // The page on which the menu of a phone was opened. Another one closes it.
  const [openOn, setOpenOn] = useState<string>();
  const isOpen = openOn === pathname;

  // A new page starts at its top, also for a keyboard or screen reader.
  useEffect(() => {
    if (shown.current !== pathname) {
      shown.current = pathname;
      document.documentElement.scrollTop = 0;
      main.current?.focus({ preventScroll: true });
    }
  }, [pathname]);

  useEffect(() => {
    if (!isOpen) {
      return;
    }

    sidebar.current?.querySelector<HTMLElement>("a, select, button")?.focus();

    function close(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpenOn(undefined);
        menuButton.current?.focus();
      }
    }

    document.addEventListener("keydown", close);

    return () => {
      document.removeEventListener("keydown", close);
    };
  }, [isOpen]);

  const current = businesses.find((item) => String(item.id) === businessId);
  const currentId = current?.id;
  const isInvented = current
    ? current.is_synthetic
    : businesses.some((item) => item.is_synthetic);

  useRememberedBusiness(currentId);

  return (
    <div className={isOpen ? "shell open" : "shell"}>
      <a className="skip" href="#content" inert={isOpen}>
        Skip to the content
      </a>
      <header className="bar">
        <button
          type="button"
          ref={menuButton}
          aria-label={isOpen ? "Close menu" : "Open menu"}
          aria-expanded={isOpen}
          aria-controls="sidebar"
          onClick={() => {
            setOpenOn(isOpen ? undefined : pathname);
          }}
        >
          <Icon name={isOpen ? "close" : "menu"} />
        </button>
        <Brand />
        <span className="where">{current?.name ?? "Business"}</span>
      </header>
      <div className="sidebar" id="sidebar" ref={sidebar}>
        <Sidebar
          account={account}
          businesses={businesses}
          current={current}
          onChoice={() => {
            setOpenOn(undefined);
          }}
        />
      </div>
      {isOpen && (
        // Only for a pointer. The button and Escape do the same.
        <div
          className="shade"
          onClick={() => {
            setOpenOn(undefined);
          }}
        />
      )}
      <div className="page" inert={isOpen}>
        {isInvented && (
          <aside className="invented" aria-label="About this data">
            <strong>Invented data.</strong> No real person or shop is shown
            here.
          </aside>
        )}
        <main id="content" tabIndex={-1} ref={main}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}

/** So that the next sign-in, or the switch of workspaces, leads here. */
function useRememberedBusiness(id: number | undefined) {
  useEffect(() => {
    if (id === undefined) {
      return;
    }

    const known = id;

    function remember() {
      rememberBusiness(known).catch(() => {
        // Only the next start is another one. Nothing here depends on it.
      });
    }

    // "Back" can show the page again without loading it.
    function rememberAgain(event: PageTransitionEvent) {
      if (event.persisted) {
        remember();
      }
    }

    remember();
    window.addEventListener("pageshow", rememberAgain);

    return () => {
      window.removeEventListener("pageshow", rememberAgain);
    };
  }, [id]);
}
