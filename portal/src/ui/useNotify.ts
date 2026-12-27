import { createContext, useContext } from "react";

export const Notify = createContext<(text: string) => void>(() => undefined);

/** Say in one short sentence that something has worked. */
export function useNotify() {
  return useContext(Notify);
}
