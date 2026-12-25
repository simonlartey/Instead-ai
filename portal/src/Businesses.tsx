import { Link } from "react-router";

import type { MyBusiness } from "./api";
import { findHome } from "./parts";

const ROLES: Record<MyBusiness["role"], string> = {
  owner: "Owner",
  manager: "Manager",
  staff: "Staff",
};

/** Where somebody with more than one business chooses one. */
export function Businesses({ businesses }: { businesses: MyBusiness[] }) {
  return (
    <>
      <title>Your businesses | Instead for business</title>
      <h1>Your businesses</h1>
      <ul className="businesses">
        {businesses.map((item) => (
          <li key={item.id}>
            <Link to={findHome(item)}>{item.name}</Link>
            <span>{ROLES[item.role]}</span>
          </li>
        ))}
      </ul>
    </>
  );
}
