import { useCallback, useRef, useState } from "react";

type Save = (send: () => Promise<void>, done: () => void) => void;

/** Send one change at a time. A second click while it runs does nothing. */
export function useSave(): [Save, boolean, unknown] {
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const isRunning = useRef(false);

  const save = useCallback<Save>((send, done) => {
    if (isRunning.current) {
      return;
    }

    isRunning.current = true;
    setIsSaving(true);
    setError(null);
    send()
      .then(done, setError)
      .finally(() => {
        isRunning.current = false;
        setIsSaving(false);
      });
  }, []);

  return [save, isSaving, error];
}
