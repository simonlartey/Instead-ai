import { Navigate, Route, Routes } from "react-router";

import { ApiError, loadMe } from "./api";
import { Businesses } from "./Businesses";
import { Catalog } from "./Catalog";
import { EvidencePage } from "./EvidencePage";
import { Layout } from "./Layout";
import { LimitedOffers } from "./LimitedOffers";
import { NewOffer } from "./NewOffer";
import { OpportunityList } from "./OpportunityList";
import { findHome, listParts } from "./parts";
import { PreviousPage } from "./PreviousPage";
import { Problem } from "./Problem";
import { Redeem } from "./Redeem";
import { Results } from "./Results";
import { Team } from "./Team";
import { Page } from "./ui/Page";
import { Pane } from "./ui/Pane";
import { useLoad } from "./useLoad";

const NOT_FOUND = (
  <Page title="Not found">
    <Pane className="narrow">
      <Problem error={new ApiError(404)} retry={() => undefined} />
    </Pane>
  </Page>
);

export function App() {
  const [loaded, retry] = useLoad(loadMe);

  if (loaded.state === "loading") {
    return (
      <main className="alone">
        <p role="status">Loading your businesses…</p>
      </main>
    );
  }

  if (loaded.state === "failed") {
    return (
      <main className="alone">
        <h1 className="sr-only">Instead for business</h1>
        <Problem error={loaded.error} retry={retry} />
      </main>
    );
  }

  // Only for the eye. The server checks each request by itself.
  const { account, last_business_id: lastId } = loaded.value;
  const businesses = loaded.value.businesses.filter(
    (item) => listParts(item).length > 0,
  );
  // With several and no last one, the person chooses.
  const start =
    businesses.find(({ id }) => id === lastId) ??
    (businesses.length === 1 ? businesses[0] : undefined);

  return (
    <Routes>
      <Route element={<Layout businesses={businesses} account={account} />}>
        <Route
          index
          element={
            start !== undefined ? (
              <Navigate to={findHome(start)} replace />
            ) : businesses.length === 0 ? (
              NOT_FOUND
            ) : (
              <Businesses businesses={businesses} />
            )
          }
        />
        {businesses.map((item) => (
          <Route
            key={item.id}
            path={String(item.id)}
            element={<Navigate to={findHome(item)} replace />}
          />
        ))}
        <Route element={<PreviousPage />}>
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
        </Route>
        <Route path="*" element={NOT_FOUND} />
      </Route>
    </Routes>
  );
}
