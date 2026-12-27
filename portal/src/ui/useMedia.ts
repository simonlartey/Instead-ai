import { useCallback, useSyncExternalStore } from "react";

// As in styles/. The first has no room for two columns, the second none for
// a sidebar.
const NARROW = "(max-width: 980px)";
const PHONE = "(max-width: 700px)";

function useMedia(query: string): boolean {
  const subscribe = useCallback(
    (changed: () => void) => {
      const list = window.matchMedia(query);
      list.addEventListener("change", changed);

      return () => {
        list.removeEventListener("change", changed);
      };
    },
    [query],
  );

  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(query).matches,
  );
}

/** Whether the details of a page are a page of their own. */
export function useIsNarrow(): boolean {
  return useMedia(NARROW);
}

export function useIsPhone(): boolean {
  return useMedia(PHONE);
}
