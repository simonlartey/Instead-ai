import { useCallback, useEffect, useRef } from "react";
import { Outlet, useLocation, useOutletContext } from "react-router";

import {
  type CatalogPage,
  type CategoryDemand,
  type DemandPage,
  loadAllOpportunities,
  loadCatalog,
  loadDemand,
  loadOffers,
  type MyBusiness,
  type OffersPage,
  type OpportunityPage,
} from "./api";
import { NotFound } from "./NotFound";
import { findPart } from "./parts";
import { Problem } from "./Problem";
import { Loading, Page } from "./ui/Page";
import { Pane } from "./ui/Pane";
import { useLoad } from "./useLoad";

/** The area and the business, which the pages compare with each other. */
export interface BusinessData {
  business: MyBusiness;
  needs: OpportunityPage;
  demand: DemandPage;
  // Empty for a role that may not open them.
  catalog: CatalogPage | null;
  offers: OffersPage | null;
  reload: () => void;
}

/**
 * Loads all of it once for the pages inside.
 *
 * So changing the page waits for nothing. It loads again in the background,
 * because people can claim an offer at any time.
 */
export function WithBusinessData() {
  const business = useOutletContext<MyBusiness | undefined>();

  // The key makes sure that nothing stays from another business.
  return business === undefined ? (
    <NotFound />
  ) : (
    <DataOf key={business.id} business={business} />
  );
}

function DataOf({ business }: { business: MyBusiness }) {
  const title = findPart(useLocation().pathname)?.name ?? "Instead";
  const permissions = business.permissions.join();
  const businessId = String(business.id);
  const load = useCallback(
    (signal: AbortSignal) => {
      const may = (permission: string) =>
        permissions.split(",").includes(permission);

      return Promise.all([
        loadAllOpportunities(businessId, signal),
        loadDemand(businessId, signal).then(sortCategories),
        may("edit_catalog") ? loadCatalog(businessId, signal) : null,
        may("manage_offers") ? loadOffers(businessId, signal) : null,
      ]);
    },
    [businessId, permissions],
  );
  const [loaded, reload] = useLoad(load);
  const shown = useRef(title);

  useEffect(() => {
    if (shown.current !== title) {
      shown.current = title;
      reload();
    }
  }, [title, reload]);

  if (loaded.state === "failed") {
    return (
      <Page title={title}>
        <Pane className="narrow">
          <Problem error={loaded.error} retry={reload} />
        </Pane>
      </Page>
    );
  }

  const value = loaded.state === "loading" ? loaded.last : loaded.value;

  if (value === undefined) {
    return <Loading title={title} />;
  }

  const [needs, demand, catalog, offers] = value;
  const data: BusinessData = {
    business,
    needs,
    demand,
    catalog,
    offers,
    reload,
  };

  return <Outlet context={data} />;
}

/** The largest first, by the last week. */
function sortCategories(demand: DemandPage): DemandPage {
  const last = ({ signs_at_least: signs }: CategoryDemand) => signs.at(-1) ?? 0;

  return {
    ...demand,
    categories: [...demand.categories].sort((a, b) => last(b) - last(a)),
  };
}

export function useBusinessData(): BusinessData {
  return useOutletContext<BusinessData>();
}
