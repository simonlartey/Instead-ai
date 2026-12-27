import { useBusinessData } from "../BusinessData";
import { countMissing, SORTS } from "../market/needs";
import { NotFound } from "../NotFound";
import { listOwnCategories } from "../own";
import { Page } from "../ui/Page";
import { Pane } from "../ui/Pane";
import { DemandFit } from "./DemandFit";
import { Hours } from "./Hours";
import { Items } from "./Items";

/** What the business sells and when it is open, beside what people miss. */
export function Catalog() {
  const { needs, catalog } = useBusinessData();

  if (catalog === null) {
    return <NotFound />;
  }

  const { locations } = catalog;
  const sold = listOwnCategories(catalog);
  // What people miss most of all that this business sells.
  const missed = needs.opportunities
    .filter((item) => sold.has(item.need.category) && countMissing(item) > 0)
    .sort(SORTS.people.compare)[0];

  /** Which one of several locations it is about. */
  function nameLocation(index: number): string {
    return locations.length === 1 ? "" : ` at location ${index + 1}`;
  }

  return (
    <Page
      title="Catalog"
      top={
        <p className="aside muted">
          What you confirm counts for {catalog.fresh_days} days
        </p>
      }
      details={{
        title: "How you meet demand",
        children: <DemandFit missed={missed} catalog={catalog} />,
      }}
    >
      {locations.length === 0 && (
        <Pane className="narrow">
          <div className="message">
            <h2>This business has no address yet</h2>
            <p className="soft">
              The people who run Instead can add it. Then you can say what you
              sell there.
            </p>
          </div>
        </Pane>
      )}
      {locations.map((location, index) => (
        <Items
          key={location.id}
          title={`What you sell${nameLocation(index)}`}
          location={location}
        />
      ))}
      {locations.map((location, index) => (
        <Hours
          key={location.id}
          title={`Opening hours${nameLocation(index)}`}
          location={location}
          missed={missed}
        />
      ))}
    </Page>
  );
}
