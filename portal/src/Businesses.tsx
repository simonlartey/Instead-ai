import type { MyBusiness } from "./api";

const ROLES: Record<MyBusiness["role"], string> = {
  owner: "Owner",
  manager: "Manager",
  staff: "Staff",
};

export function Businesses({ businesses }: { businesses: MyBusiness[] }) {
  return (
    <>
      <title>Your businesses | Instead for business</title>
      <h1>Your businesses</h1>
      <ul className="businesses">
        {businesses.map((item) => (
          <li key={item.id}>
            <strong>{item.name}</strong>
            <span>{ROLES[item.role]}</span>
          </li>
        ))}
      </ul>
    </>
  );
}
