import { Outlet } from "react-router";

import type { MyBusiness } from "./api";

export function Layout({ businesses }: { businesses: MyBusiness[] }) {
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
        <a href="/dashboard">Back to Instead</a>
      </header>
      {businesses.some((item) => item.is_synthetic) && (
        <aside className="invented" aria-label="About this data">
          <strong>Invented data.</strong> No real person or shop is shown here.
        </aside>
      )}
      <main id="content" tabIndex={-1}>
        <Outlet />
      </main>
    </>
  );
}
