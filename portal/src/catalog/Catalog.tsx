import { Link, useNavigate, useParams } from "react-router";

import type { CatalogLocation, CatalogOffer } from "../api";
import { useBusinessData } from "../BusinessData";
import { countMissing, SORTS } from "../market/needs";
import { NotFound } from "../NotFound";
import { listOwnCategories } from "../own";
import { Page } from "../ui/Page";
import { Pane } from "../ui/Pane";
import { useIsNarrow } from "../ui/useMedia";
import { useNotify } from "../ui/useNotify";
import { DemandFit } from "./DemandFit";
import { Hours } from "./Hours";
import { HoursForm } from "./HoursForm";
import { ItemForm } from "./ItemForm";
import { Items } from "./Items";

/** What the business sells and when it is open, beside what people miss. */
export function Catalog() {
  const { form, id } = useParams();
  const { business, needs, catalog, reload } = useBusinessData();
  const isNarrow = useIsNarrow();
  const navigate = useNavigate();
  const notify = useNotify();
  const path = `/${business.id}/catalog`;

  if (catalog === null) {
    return <NotFound />;
  }

  const { locations } = catalog;
  const sold = listOwnCategories(catalog);
  // What people miss most of all that this business sells.
  const missed = needs.opportunities
    .filter((item) => sold.has(item.need.category) && countMissing(item) > 0)
    .sort(SORTS.people.compare)[0];
  const shared = {
    cancel: path,
    reload,
    done: (text: string) => {
      reload();
      void navigate(path);
      notify(text);
    },
  };
  const opened = form === undefined ? undefined : findForm(locations, form, id);

  if (form !== undefined && opened === undefined) {
    return <NotFound />;
  }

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
      details={
        opened === undefined
          ? {
              title: "How you meet demand",
              children: <DemandFit missed={missed} catalog={catalog} />,
            }
          : {
              title:
                opened.form === "hours"
                  ? "Edit opening hours"
                  : opened.item
                    ? "Edit item"
                    : "Add an item",
              // A narrow screen has the way back instead.
              action: !isNarrow && (
                <Link className="button small" to={path}>
                  Close
                </Link>
              ),
              children:
                opened.form === "hours" ? (
                  <HoursForm
                    // A newer version starts again from what was saved.
                    key={opened.location.hours.version}
                    location={opened.location}
                    today={catalog.today}
                    {...shared}
                  />
                ) : (
                  <ItemForm
                    key={`${opened.item?.id} ${opened.item?.version}`}
                    locationId={opened.location.id}
                    choices={catalog.choices}
                    offer={opened.item}
                    {...shared}
                  />
                ),
              isOpen: true,
              back: { to: path, label: "Catalog" },
            }
      }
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
          shown={opened?.item?.id}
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

interface Opened {
  form: "hours" | "items";
  location: CatalogLocation;
  item?: CatalogOffer | undefined;
}

/** The address is /hours/LOCATION, /add/LOCATION or /items/ITEM. */
function findForm(
  locations: CatalogLocation[],
  form: string,
  id: string | undefined,
): Opened | undefined {
  if (form === "items") {
    return locations
      .flatMap((location) =>
        location.offers.map((item): Opened => ({
          form: "items",
          location,
          item,
        })),
      )
      .find(({ item }) => String(item?.id) === id);
  }

  const location = locations.find((place) => String(place.id) === id);

  return location === undefined || (form !== "hours" && form !== "add")
    ? undefined
    : { form: form === "hours" ? "hours" : "items", location };
}
