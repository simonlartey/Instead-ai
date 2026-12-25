import { useCallback } from "react";
import { Link, useParams } from "react-router";

import { type AtLeast, loadResults, type ResultsPage } from "./api";
import { Problem } from "./Problem";
import { Table } from "./Table";
import { useLoad } from "./useLoad";
import { describeDay, describeDetails } from "./words";

export function Results() {
  const { businessId = "", offerId = "" } = useParams();
  const load = useCallback(
    (signal: AbortSignal) => loadResults(businessId, offerId, signal),
    [businessId, offerId],
  );
  const [loaded, reload] = useLoad(load);

  if (loaded.state === "loading") {
    return <p role="status">Loading what came of it…</p>;
  }

  if (loaded.state === "failed") {
    return <Problem error={loaded.error} retry={reload} />;
  }

  const page = loaded.value;
  const { offer, claimed, came } = page;

  return (
    <>
      <title>{`${offer.title} | Instead for business`}</title>
      <p>
        <Link to={`/${businessId}/offers`}>All limited offers</Link>
      </p>
      <h1>What came of “{offer.title}”</h1>
      <section>
        <h2>From the offer to the counter</h2>
        <Table
          columns={["Step", "People"]}
          rows={[
            [
              "Were told in Instead",
              describe(page.told_at_least, page.smallest_group),
            ],
            ["Claimed one of the places", String(claimed)],
            [
              "Came and used it",
              claimed === 0 ? "0" : `${came} of the ${claimed}`,
            ],
          ]}
        />
        <p>
          People can also find the offer without a message, so more can claim
          it than were told. We count only people who still have messages on.
        </p>
      </section>
      <Change page={page} />
    </>
  );
}

function Change({ page }: { page: ResultsPage }) {
  const { need, offer, smallest_group: smallest } = page;
  const { before, after } = need;

  return (
    <section>
      <h2>The need before and after</h2>
      <p>
        {offer.need.category_label}. {describeDetails(offer.need)}. Each column
        is about four weeks.
      </p>
      {need.is_too_early ? (
        <p className="old">
          The four weeks after the start are not over. Look again on{" "}
          {describeDay(need.after_ready_on)}.
        </p>
      ) : (
        after === null && (
          <p className="old">Nothing was counted in the weeks after it.</p>
        )
      )}
      {before === null && (
        <p className="old">Nothing was counted in the weeks before it.</p>
      )}
      {(before !== null || after !== null) && (
        <Table
          columns={[
            "People who",
            ...(before ? [`Before, until ${describeDay(before.last_day)}`] : []),
            ...(after ? [`After, until ${describeDay(after.last_day)}`] : []),
          ]}
          rows={(
            [
              ["Asked for this", "asked_at_least"],
              ["Found nothing after a search", "not_found_at_least"],
              ["Found something after a search", "found_at_least"],
            ] as const
          ).map(([name, key]) => [
            name,
            ...(before ? [describe(before[key], smallest)] : []),
            ...(after ? [describe(after[key], smallest)] : []),
          ])}
        />
      )}
      <p>
        <strong>This is no proof.</strong> A holiday, the weather or another
        shop can change these numbers too, and people answer only if they want
        to.
      </p>
    </section>
  );
}

function describe(count: AtLeast, smallest: number): string {
  return count === null ? `Fewer than ${smallest}` : `${count} or more`;
}
