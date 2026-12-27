import { useCallback } from "react";
import { useNavigate, useParams } from "react-router";

import { loadEvidence, loadOffers } from "./api";
import { LimitedOfferForm } from "./LimitedOfferForm";
import { Problem } from "./Problem";
import { useNotify } from "./ui/useNotify";
import { useLoad } from "./useLoad";

export function NewOffer() {
  const { businessId = "", opportunityId = "" } = useParams();
  const navigate = useNavigate();
  const notify = useNotify();
  const load = useCallback(
    (signal: AbortSignal) =>
      Promise.all([
        loadEvidence(businessId, opportunityId, signal),
        loadOffers(businessId, signal),
      ]),
    [businessId, opportunityId],
  );
  const [loaded, reload] = useLoad(load);

  if (loaded.state === "loading") {
    return <p role="status">Loading what people look for…</p>;
  }

  if (loaded.state === "failed") {
    return <Problem error={loaded.error} retry={reload} />;
  }

  const [evidence, page] = loaded.value;

  return (
    <>
      <title>Write an offer | Instead for business</title>
      <h1>Write an offer</h1>
      {page.location_ids.length === 0 ? (
        <p>
          This business has no address yet. The people who run Instead can add
          it.
        </p>
      ) : (
        <div className="card">
          <LimitedOfferForm
            businessId={businessId}
            page={page}
            opportunityId={opportunityId}
            need={evidence.opportunity.need}
            cancel={() => {
              void navigate(`/${businessId}/opportunities/${opportunityId}`);
            }}
            done={() => {
              void navigate(`/${businessId}/offers`);
              notify("The draft was saved.");
            }}
            reload={reload}
          />
        </div>
      )}
    </>
  );
}
