import { NavLink, useLocation, useNavigate } from "react-router";

import type { Me, MyBusiness } from "./api";
import { Icon } from "./Icon";
import { listParts, ROLES } from "./parts";

interface Props {
  account: Me["account"];
  businesses: MyBusiness[];
  current: MyBusiness | undefined;
  /** A part was chosen, perhaps the one that is open already. */
  onChoice: () => void;
}

/** The workspace, the business and its parts, as in the dashboard. */
export function Sidebar({ account, businesses, current, onChoice }: Props) {
  return (
    <>
      <Brand />
      {/* The dashboard has the same one, in templates/dashboard.html. */}
      <nav className="workspaces" aria-label="Workspace">
        <a href="/dashboard" title="Personal workspace">
          <Icon name="user" />
          Personal
        </a>
        <a href="/business" title="Business workspace" aria-current="true">
          <Icon name="store" />
          Business
        </a>
      </nav>
      <Selector businesses={businesses} current={current} />
      {current !== undefined && (
        <nav className="parts" aria-label="Business portal">
          {listParts(current).map(({ path, name, icon }) => (
            <NavLink
              key={path}
              to={`/${current.id}/${path}`}
              onClick={onChoice}
            >
              <Icon name={icon} />
              {name}
            </NavLink>
          ))}
        </nav>
      )}
      <footer>
        <p>
          <span className="quiet">Signed in as</span>
          <strong>{account.name}</strong>
          <span className="quiet">{account.email}</span>
        </p>
        <form action="/logout" method="post">
          <button type="submit">
            <Icon name="out" />
            Sign out
          </button>
        </form>
      </footer>
    </>
  );
}

export function Brand() {
  return (
    <span className="brand">
      <span className="mark">
        <img src="/static/images/instead-logo.svg" alt="" />
      </span>
      Instead
    </span>
  );
}

function Selector({ businesses, current }: Pick<Props, "businesses" | "current">) {
  const navigate = useNavigate();
  const { pathname } = useLocation();

  if (businesses.length < 2) {
    return (
      current && (
        <p className="selector">
          <strong>{current.name}</strong>
          <span className="quiet">{ROLES[current.role]}</span>
        </p>
      )
    );
  }

  // Stay in the same part of the portal, if the role allows it.
  function change(value: string) {
    const next = businesses.find(({ id }) => String(id) === value);
    const allowed = listParts(next);
    const part =
      allowed.find(({ path }) => pathname.endsWith(`/${path}`)) ?? allowed[0];
    void navigate(`/${value}/${part?.path ?? ""}`);
  }

  return (
    <div className="selector">
      <label>
        Business
        <select
          value={current?.id ?? ""}
          onChange={(event) => {
            change(event.target.value);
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
      {current && <span className="quiet">{ROLES[current.role]}</span>}
    </div>
  );
}
