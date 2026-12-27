import type { MyBusiness } from "./api";
import { BusinessLinks } from "./BusinessMenu";
import { Page } from "./ui/Page";
import { Pane } from "./ui/Pane";

/** Where somebody with more than one business chooses one. */
export function Businesses({ businesses }: { businesses: MyBusiness[] }) {
  return (
    <Page title="Your businesses">
      <Pane title="Which one do you want to open?" isLead className="narrow">
        <div className="pane-body">
          <BusinessLinks businesses={businesses} current={undefined} />
        </div>
      </Pane>
    </Page>
  );
}
