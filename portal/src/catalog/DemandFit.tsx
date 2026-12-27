import { Link } from "react-router";

import type { CatalogPage, Opportunity } from "../api";
import { useBusinessData } from "../BusinessData";
import { Comparison } from "../market/Comparison";
import { countMissing, nameNeed } from "../market/needs";
import { findOwnItem } from "../own";

interface Props {
  missed: Opportunity | undefined;
  catalog: CatalogPage;
}

/** The catalog beside the need that matters most for it. */
export function DemandFit({ missed, catalog }: Props) {
  const { business } = useBusinessData();
  const market = `/${business.id}/opportunities`;
  const own = missed && findOwnItem(catalog, missed.need.category);

  if (missed === undefined || own === undefined) {
    return (
      <section className="section">
        <p className="soft">
          Nothing that you sell is missing here right now. A complete catalog
          makes sure that you count as soon as it is.
        </p>
        <p className="caption">
          <Link className="link" to={market}>
            See what people can’t find
          </Link>
        </p>
      </section>
    );
  }

  return (
    <>
      <section className="section first">
        <h3 className="lead">{nameNeed(missed.need)}</h3>
        <p className="muted">
          The largest unmet need in what you sell. {countMissing(missed)}+
          people found nothing.
        </p>
      </section>
      <section className="section">
        <Comparison need={missed.need} own={own} />
      </section>
      <section className="section">
        <Link className="button wide" to={`${market}/${missed.id}`}>
          See the evidence
        </Link>
      </section>
    </>
  );
}
