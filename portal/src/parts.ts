import type { MyBusiness } from "./api";

export const ROLES: Record<MyBusiness["role"], string> = {
  owner: "Owner",
  manager: "Manager",
  staff: "Staff",
};

/**
 * Each part of the portal, and the permission that it needs.
 *
 * The first ones are for each day, and are always in reach on a phone. The
 * settings are about the business itself.
 */
export const PARTS = [
  {
    path: "home",
    name: "Home",
    icon: "home",
    permission: "see_opportunities",
    isSetting: false,
  },
  {
    path: "opportunities",
    name: "Market",
    icon: "market",
    permission: "see_opportunities",
    isSetting: false,
  },
  {
    path: "offers",
    name: "Offers",
    icon: "percent",
    permission: "manage_offers",
    isSetting: false,
  },
  {
    path: "redeem",
    name: "Redeem",
    icon: "scan",
    permission: "redeem_offers",
    isSetting: false,
  },
  {
    path: "catalog",
    name: "Catalog",
    icon: "list",
    permission: "edit_catalog",
    isSetting: true,
  },
  {
    path: "team",
    name: "Team",
    icon: "people",
    permission: "manage_team",
    isSetting: true,
  },
] as const;

export type Part = (typeof PARTS)[number];

export function listParts(business: MyBusiness | undefined): Part[] {
  return PARTS.filter(({ permission }) =>
    business?.permissions.includes(permission),
  );
}

/** The first page that this role may open. */
export function findHome(business: MyBusiness): string {
  return `/${business.id}/${listParts(business)[0]?.path ?? ""}`;
}

/** The part that an address belongs to. */
export function findPart(pathname: string): Part | undefined {
  const [, , path] = pathname.split("/");

  return PARTS.find((part) => part.path === path);
}

/** The same part in another business, if the role there allows it. */
export function findSame(business: MyBusiness, pathname: string): string {
  const part = findPart(pathname);

  return part && listParts(business).includes(part)
    ? `/${business.id}/${part.path}`
    : findHome(business);
}
