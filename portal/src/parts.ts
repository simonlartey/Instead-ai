import type { MyBusiness } from "./api";

/** Each part of the portal, and the permission that it needs. */
export const PARTS = [
  {
    path: "opportunities",
    name: "What people can’t find",
    permission: "see_opportunities",
  },
  { path: "offers", name: "Limited offers", permission: "manage_offers" },
  { path: "redeem", name: "Take a code", permission: "redeem_offers" },
  { path: "catalog", name: "What you offer", permission: "edit_catalog" },
  { path: "team", name: "Your team", permission: "manage_team" },
];

export function listParts(business: MyBusiness | undefined) {
  return PARTS.filter(({ permission }) =>
    business?.permissions.includes(permission),
  );
}

/** The first page that this role may open. */
export function findHome(business: MyBusiness): string {
  return `/${business.id}/${listParts(business)[0]?.path ?? ""}`;
}
