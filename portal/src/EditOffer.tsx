import { useNavigate, useParams } from "react-router";

import { useBusinessData } from "./BusinessData";
import { LimitedOfferForm } from "./LimitedOfferForm";
import { NotFound } from "./NotFound";
import { useNotify } from "./ui/useNotify";

/** Change a draft. Nothing else can be changed. */
export function EditOffer() {
  const { offerId } = useParams();
  const { business, offers, reload } = useBusinessData();
  const navigate = useNavigate();
  const notify = useNotify();
  const offer = offers?.offers.find(
    ({ id, state }) => String(id) === offerId && state === "draft",
  );
  const path = `/${business.id}/offers/${offerId ?? ""}`;

  if (offers === null || offer === undefined) {
    return <NotFound />;
  }

  return (
    <>
      <title>{`${offer.title} | Instead for business`}</title>
      <h1>Change “{offer.title}”</h1>
      <div className="card">
        <LimitedOfferForm
          key={offer.version}
          businessId={String(business.id)}
          page={offers}
          opportunityId={offer.opportunity_id}
          need={offer.need}
          offer={offer}
          cancel={() => {
            void navigate(path);
          }}
          reload={reload}
          done={() => {
            reload();
            void navigate(path);
            notify("The draft was saved.");
          }}
        />
      </div>
    </>
  );
}
