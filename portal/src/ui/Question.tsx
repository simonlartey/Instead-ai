import type { ReactNode } from "react";

import { SaveProblem } from "../SaveProblem";
import { Modal } from "./Modal";

interface Props {
  title: string;
  children: ReactNode;
  confirm: string;
  /** What the safe answer says. It is chosen first. */
  keep: string;
  isSaving: boolean;
  error: unknown;
  yes: () => void;
  no: () => void;
  reload: () => void;
}

/** Asks before a step that can't be undone as easily. */
export function Question(props: Props) {
  const { title, children, confirm, keep, isSaving, error } = props;
  const { yes, no, reload } = props;

  return (
    <Modal title={title} close={no}>
      <p className="soft">{children}</p>
      <SaveProblem error={error} reload={reload} />
      <div className="actions">
        <button
          type="button"
          className="button primary"
          disabled={isSaving}
          onClick={yes}
        >
          {confirm}
        </button>
        <button type="button" className="button" autoFocus onClick={no}>
          {keep}
        </button>
      </div>
    </Modal>
  );
}
