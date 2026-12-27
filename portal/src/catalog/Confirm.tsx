import { SaveProblem } from "../SaveProblem";
import { useBusinessData } from "../BusinessData";
import { useNotify } from "../ui/useNotify";
import { useSave } from "../useSave";

interface Props {
  /** What the button says, such as “Yes, still right”. */
  answer: string;
  send: () => Promise<void>;
  done: string;
}

/** Asks if something old is still right. Saying yes makes it count again. */
export function Confirm({ answer, send, done }: Props) {
  const { reload } = useBusinessData();
  const notify = useNotify();
  const [save, isSaving, error] = useSave();

  return (
    <div className="confirm">
      <p>
        <strong>This is too old to count.</strong> Is it still right?
      </p>
      <button
        type="button"
        className="button small"
        disabled={isSaving}
        onClick={() => {
          save(send, () => {
            notify(done);
            reload();
          });
        }}
      >
        {answer}
      </button>
      <SaveProblem error={error} reload={reload} />
    </div>
  );
}
