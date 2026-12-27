import { Link, NavLink } from "react-router";

import type { Me, MyBusiness } from "./api";
import { BusinessMenu } from "./BusinessMenu";
import { Icon } from "./Icon";
import { listParts, type Part } from "./parts";
import { findInitials } from "./words";

export interface FrameProps {
  account: Me["account"];
  businesses: MyBusiness[];
  current: MyBusiness | undefined;
}

/** The workspace, the business and its parts, as in the dashboard. */
export function Sidebar({ account, businesses, current }: FrameProps) {
  const parts = listParts(current);

  return (
    <div className="sidebar">
      <Brand />
      <Workspaces />
      <BusinessMenu businesses={businesses} current={current} />
      {current?.permissions.includes("manage_offers") && (
        <Link
          className="button new-offer"
          to={`/${current.id}/offers/new`}
          title="New offer"
        >
          <Icon name="plus" />
          <span>New offer</span>
        </Link>
      )}
      <PartLinks
        label="Business"
        business={current}
        parts={parts.filter(({ isSetting }) => !isSetting)}
      />
      <PartLinks
        label="Settings"
        business={current}
        parts={parts.filter(({ isSetting }) => isSetting)}
      />
      <Account account={account} />
    </div>
  );
}

export function Brand() {
  return (
    <span className="brand">
      <span className="mark">
        <img src="/static/images/instead-logo.svg" alt="" />
      </span>
      <span>Instead</span>
    </span>
  );
}

/** The dashboard has the same switch, in templates/dashboard.html. */
export function Workspaces() {
  return (
    <nav className="workspaces" aria-label="Workspace">
      <a href="/dashboard" title="Personal workspace">
        <Icon name="user" />
        <span>Personal</span>
      </a>
      <a href="/business" title="Business workspace" aria-current="true">
        <Icon name="store" />
        <span>Business</span>
      </a>
    </nav>
  );
}

interface PartLinksProps {
  label: string;
  business: MyBusiness | undefined;
  parts: Part[];
  onChoice?: () => void;
}

export function PartLinks(props: PartLinksProps) {
  const { label, business, parts, onChoice } = props;

  if (business === undefined || parts.length === 0) {
    return null;
  }

  return (
    <nav className="parts" aria-label={label}>
      {parts.map(({ path, name, icon }) => (
        <NavLink
          key={path}
          to={`/${business.id}/${path}`}
          title={name}
          onClick={onChoice}
        >
          <Icon name={icon} />
          <span>{name}</span>
        </NavLink>
      ))}
    </nav>
  );
}

export function Account({ account }: Pick<FrameProps, "account">) {
  return (
    <footer className="account">
      <span className="avatar" aria-hidden="true">
        {findInitials(account.name)}
      </span>
      <p>
        <strong>{account.name}</strong>
        <span>{account.email}</span>
      </p>
      <form action="/logout" method="post">
        <button type="submit" aria-label="Sign out" title="Sign out">
          <Icon name="out" />
        </button>
      </form>
    </footer>
  );
}
