import { Navigate, Route, Routes } from "react-router";

import { loadMe } from "./api";
import { WithBusinessData } from "./BusinessData";
import { Businesses } from "./Businesses";
import { Catalog } from "./catalog/Catalog";
import { Catalog as CatalogForms } from "./Catalog";
import { Home } from "./home/Home";
import { Layout } from "./Layout";
import { Demand } from "./market/Demand";
import { Market } from "./market/Market";
import { NotFound } from "./NotFound";
import { findHome, listParts } from "./parts";
import { EditOffer } from "./offers/EditOffer";
import { NewOffer } from "./offers/NewOffer";
import { Offers } from "./offers/Offers";
import { PreviousPage } from "./PreviousPage";
import { Problem } from "./Problem";
import { Redeem } from "./redeem/Redeem";
import { Team } from "./Team";
import { useLoad } from "./useLoad";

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
              <NotFound />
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
        <Route element={<WithBusinessData />}>
          <Route path=":businessId/home" element={<Home />} />
          <Route
            path=":businessId/opportunities/demand/:category?"
            element={<Demand />}
          />
          <Route
            path=":businessId/opportunities/:opportunityId?"
            element={<Market />}
          />
          <Route path=":businessId/offers/:offerId?" element={<Offers />} />
          <Route
            path=":businessId/offers/:offerId/results"
            element={<Navigate to=".." relative="path" replace />}
          />
          <Route
            path=":businessId/offers/:offerId/edit"
            element={<EditOffer />}
          />
          <Route
            path=":businessId/offers/new/:opportunityId?"
            element={<NewOffer />}
          />
          <Route
            path=":businessId/catalog/:form?/:id?"
            element={<Catalog />}
          />
        </Route>
        <Route path=":businessId/redeem" element={<Redeem />} />
        <Route element={<PreviousPage />}>
          <Route
            path=":businessId/catalog/hours/:id"
            element={<CatalogForms />}
          />
          <Route
            path=":businessId/team"
            element={<Team reloadBusinesses={retry} />}
          />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
