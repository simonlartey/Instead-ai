import type { MyBusiness } from "./api";

export const ROLES: Record<MyBusiness["role"], string> = {
  owner: "Owner",
  manager: "Manager",
  staff: "Staff",
};

/** Each part of the portal, and the permission that it needs. */
export const PARTS = [
  {
    path: "opportunities",
    name: "What people can’t find",
    icon: "search",
    permission: "see_opportunities",
  },
  {
    path: "offers",
    name: "Limited offers",
    icon: "percent",
    permission: "manage_offers",
  },
  {
    path: "redeem",
    name: "Take a code",
    icon: "scan",
    permission: "redeem_offers",
  },
  {
    path: "catalog",
    name: "What you offer",
    icon: "list",
    permission: "edit_catalog",
  },
  {
    path: "team",
    name: "Your team",
    icon: "people",
    permission: "manage_team",
  },
] as const;

export function listParts(business: MyBusiness | undefined) {
  return PARTS.filter(({ permission }) =>
    business?.permissions.includes(permission),
  );
}

/** The first page that this role may open. */
export function findHome(business: MyBusiness): string {
  return `/${business.id}/${listParts(business)[0]?.path ?? ""}`;
}
