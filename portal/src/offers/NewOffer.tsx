import { Link, useParams } from "react-router";

import { useBusinessData } from "../BusinessData";
import { PeopleBar } from "../charts/marks";
import {
  countMissing,
  describeTerms,
  nameNeed,
  SORTS,
} from "../market/needs";
import { NotFound } from "../NotFound";
import { listOwnCategories } from "../own";
import { Page } from "../ui/Page";
import { Pane } from "../ui/Pane";
import { describeAtLeast } from "../words";
import { DraftForm } from "./DraftForm";

const TITLE = "New offer";

/** A new draft. Without a need, somebody chooses one first. */
export function NewOffer() {
  const { opportunityId } = useParams();
  const { business, needs, offers } = useBusinessData();
  const found = needs.opportunities.find(({ id }) => id === opportunityId);

  if (offers === null || (opportunityId !== undefined && !found)) {
    return <NotFound />;
  }

  if (offers.location_ids.length === 0) {
    return (
      <Page title={TITLE}>
        <Pane className="narrow">
          <div className="message">
            <h2>This business has no address yet</h2>
            <p className="soft">
              An offer needs a place where people get it. The people who run
              Instead can add it.
            </p>
          </div>
        </Pane>
      </Page>
    );
  }

  return found === undefined ? (
    <ChooseNeed />
  ) : (
    <DraftForm
      key={found.id}
      title={TITLE}
      page={offers}
      opportunityId={found.id}
      need={found.need}
      back={`/${business.id}/opportunities/${found.id}`}
      next={`/${business.id}/offers`}
    />
  );
}

function ChooseNeed() {
  const { business, needs, catalog } = useBusinessData();
  const sold = listOwnCategories(catalog);
  const smallest = needs.community.minimum_group_size;
  const listed = [...needs.opportunities].sort(
    (a, b) =>
      Number(sold.has(b.need.category)) - Number(sold.has(a.need.category)) ||
      SORTS.people.compare(a, b),
  );
  const most = Math.max(smallest, ...listed.map(countMissing));

  if (listed.length === 0) {
    return (
      <Page title={TITLE}>
        <Pane className="narrow">
          <div className="message">
            <h2>There is no need to answer yet</h2>
            <p className="soft">
              A need appears when at least {smallest} people had it within four
              weeks. We don’t show smaller groups, so that nobody can be
              recognized.
            </p>
          </div>
        </Pane>
      </Page>
    );
  }

  return (
    <Page title={TITLE}>
      <Pane
        className="narrow"
        isLead
        title="Which need do you want to serve?"
        about="An offer answers one need, and the people who asked for it are told about it."
      >
        <ul>
          {listed.map((item) => (
            <li key={item.id}>
              <Link
                className="need-choice row"
                to={`/${business.id}/offers/new/${item.id}`}
              >
                <span>
                  <strong>{nameNeed(item.need)}</strong>{" "}
                  <span className="muted">{describeTerms(item.need)}</span>
                </span>
                <PeopleBar
                  count={countMissing(item)}
                  most={most}
                  step={smallest}
                  isMissing
                />
                <span className="missing-count">
                  <b>
                    {describeAtLeast(item.people_at_least.not_found, smallest)}
                  </b>{" "}
                  <span className="muted">found nothing</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </Pane>
    </Page>
  );
}
