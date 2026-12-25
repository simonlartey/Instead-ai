import { Navigate, Route, Routes } from "react-router";

import { ApiError, loadBusinesses } from "./api";
import { Businesses } from "./Businesses";
import { Catalog } from "./Catalog";
import { EvidencePage } from "./EvidencePage";
import { Layout } from "./Layout";
import { LimitedOffers } from "./LimitedOffers";
import { NewOffer } from "./NewOffer";
import { OpportunityList } from "./OpportunityList";
import { findHome, listParts } from "./parts";
import { Problem } from "./Problem";
import { Redeem } from "./Redeem";
import { Results } from "./Results";
import { Team } from "./Team";
import { useLoad } from "./useLoad";

const NOT_FOUND = <Problem error={new ApiError(404)} retry={() => undefined} />;

export function App() {
  const [loaded, retry] = useLoad(loadBusinesses);

  if (loaded.state === "loading") {
    return (
      <main>
        <p role="status">Loading your businesses…</p>
      </main>
    );
  }

  if (loaded.state === "failed") {
    return (
      <main>
        <Problem error={loaded.error} retry={retry} />
      </main>
    );
  }

  // Only for the eye. The server checks each request by itself.
  const businesses = loaded.value.filter(
    (item) => listParts(item).length > 0,
  );
  const [first, second] = businesses;

  return (
    <Routes>
      <Route element={<Layout businesses={businesses} />}>
        <Route
          index
          element={
            first === undefined ? (
              NOT_FOUND
            ) : second === undefined ? (
              <Navigate to={findHome(first)} replace />
            ) : (
              <Businesses businesses={businesses} />
            )
          }
        />
        <Route
          path=":businessId/opportunities"
          element={<OpportunityList />}
        />
        <Route
          path=":businessId/opportunities/:opportunityId"
          element={<EvidencePage />}
        />
        <Route path=":businessId/offers" element={<LimitedOffers />} />
        <Route
          path=":businessId/offers/new/:opportunityId"
          element={<NewOffer />}
        />
        <Route
          path=":businessId/offers/:offerId/results"
          element={<Results />}
        />
        <Route path=":businessId/redeem" element={<Redeem />} />
        <Route path=":businessId/catalog" element={<Catalog />} />
        <Route
          path=":businessId/team"
          element={<Team reloadBusinesses={retry} />}
        />
        <Route path="*" element={NOT_FOUND} />
      </Route>
    </Routes>
  );
}
