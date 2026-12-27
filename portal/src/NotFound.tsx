import { ApiError } from "./api";
import { Problem } from "./Problem";
import { Page } from "./ui/Page";
import { Pane } from "./ui/Pane";

export function NotFound() {
  return (
    <Page title="Not found">
      <Pane className="narrow">
        <Problem error={new ApiError(404)} retry={() => undefined} />
      </Pane>
    </Page>
  );
}
