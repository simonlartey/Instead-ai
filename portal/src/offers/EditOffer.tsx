import { useParams } from "react-router";

import { useBusinessData } from "../BusinessData";
import { NotFound } from "../NotFound";
import { DraftForm } from "./DraftForm";

/** Change a draft. Nothing else can be changed. */
export function EditOffer() {
  const { offerId } = useParams();
  const { business, offers } = useBusinessData();
  const offer = offers?.offers.find(
    ({ id, state }) => String(id) === offerId && state === "draft",
  );

  if (offers === null || offer === undefined) {
    return <NotFound />;
  }

  const path = `/${business.id}/offers/${offer.id}`;

  return (
    <DraftForm
      // Another version starts again from what was saved.
      key={offer.version}
      title="Change the draft"
      page={offers}
      opportunityId={offer.opportunity_id}
      need={offer.need}
      offer={offer}
      back={path}
      next={path}
    />
  );
}
