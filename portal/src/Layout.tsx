import { useEffect, useRef } from "react";
import {
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
  useParams,
} from "react-router";

import type { MyBusiness } from "./api";

// Each part of the portal, and the permission that it needs.
const PARTS = [
  {
    path: "opportunities",
    name: "What people can’t find",
    permission: "see_opportunities",
  },
  { path: "catalog", name: "What you offer", permission: "edit_catalog" },
];

export function Layout({ businesses }: { businesses: MyBusiness[] }) {
  const { businessId } = useParams();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const main = useRef<HTMLElement>(null);
  const shown = useRef(pathname);

  // A new page starts at its top, also for a keyboard or screen reader.
  useEffect(() => {
    if (shown.current !== pathname) {
      shown.current = pathname;
      document.documentElement.scrollTop = 0;
      main.current?.focus({ preventScroll: true });
    }
  }, [pathname]);

  const current = businesses.find((item) => String(item.id) === businessId);
  const parts = PARTS.filter(({ permission }) =>
    current?.permissions.includes(permission),
  );
  const isInvented = current
    ? current.is_synthetic
    : businesses.some((item) => item.is_synthetic);

  return (
    <>
      <a className="skip" href="#content">
        Skip to the content
      </a>
      <header className="bar">
        <span className="brand">
          <img src="/static/images/instead-logo.svg" alt="" />
          Instead for business
        </span>
        {businesses.length > 1 ? (
          <label>
            Business
            <select
              value={current?.id ?? ""}
              onChange={(event) => {
                // Stay in the same part of the portal.
                const part =
                  PARTS.find(({ path }) => pathname.endsWith(`/${path}`)) ??
                  PARTS[0];
                void navigate(`/${event.target.value}/${part?.path ?? ""}`);
              }}
            >
              {current === undefined && <option value="">Choose one</option>}
              {businesses.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <span>{current?.name}</span>
        )}
        <a href="/dashboard">Back to Instead</a>
      </header>
      {current !== undefined && parts.length > 1 && (
        <nav className="parts" aria-label="Business portal">
          {parts.map(({ path, name }) => (
            <NavLink key={path} to={`/${current.id}/${path}`}>
              {name}
            </NavLink>
          ))}
        </nav>
      )}
      {isInvented && (
        <aside className="invented" aria-label="About this data">
          <strong>Invented data.</strong> No real person or shop is shown here.
        </aside>
      )}
      <main id="content" tabIndex={-1} ref={main}>
        <Outlet />
      </main>
    </>
  );
}
