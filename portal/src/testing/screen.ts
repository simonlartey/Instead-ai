import { vi } from "vitest";

const WIDTHS = { laptop: 1440, tablet: 900, phone: 390 };

/** jsdom draws nothing, so this answers what the page asks about its width. */
export function showOn(device: keyof typeof WIDTHS) {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: WIDTHS[device] <= Number(/max-width: (\d+)px/.exec(query)?.[1]),
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
}
