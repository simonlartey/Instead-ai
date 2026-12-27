import { NavLink } from "react-router";

/** The two views of the market. */
export function MarketTabs({ businessId }: { businessId: number }) {
  const path = `/${businessId}/opportunities`;

  return (
    <nav className="tabs" aria-label="Market">
      <NavLink to={path} end>
        Unmet needs
      </NavLink>
      <NavLink to={`${path}/demand`}>Demand</NavLink>
    </nav>
  );
}
