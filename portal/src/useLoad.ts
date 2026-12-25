import { useCallback, useEffect, useState } from "react";

export type Loaded<T> =
  // While something new loads, `last` is what was there before.
  | { state: "loading"; last: T | undefined }
  | { state: "ready"; value: T }
  | { state: "failed"; error: unknown };

type Finished<T> = Exclude<Loaded<T>, { state: "loading" }>;

/** Load something, and again if `load` changes or `retry` is called. */
export function useLoad<T>(
  load: (signal: AbortSignal) => Promise<T>,
): [Loaded<T>, () => void] {
  const [attempt, setAttempt] = useState({ load });
  const [result, setResult] = useState<{ of: object; loaded: Finished<T> }>();

  if (attempt.load !== load) {
    setAttempt({ load });
  }

  useEffect(() => {
    const controller = new AbortController();

    // An older answer never replaces a newer one.
    function finish(loaded: Finished<T>) {
      if (!controller.signal.aborted) {
        setResult({ of: attempt, loaded });
      }
    }

    attempt.load(controller.signal).then(
      (value) => {
        finish({ state: "ready", value });
      },
      (error: unknown) => {
        finish({ state: "failed", error });
      },
    );

    return () => {
      controller.abort();
    };
  }, [attempt]);

  const retry = useCallback(() => {
    setAttempt({ load });
  }, [load]);

  if (result?.of === attempt) {
    return [result.loaded, retry];
  }

  const last =
    result?.loaded.state === "ready" ? result.loaded.value : undefined;

  return [{ state: "loading", last }, retry];
}
