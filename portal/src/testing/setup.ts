import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

import { showOn } from "./screen";

// jsdom has no dialogs yet.
HTMLDialogElement.prototype.showModal = function () {
  this.open = true;
};
HTMLDialogElement.prototype.close = function () {
  this.open = false;
};

// Nor sizes. Each element that is measured is this wide.
class FixedSize {
  readonly tell: ResizeObserverCallback;

  constructor(tell: ResizeObserverCallback) {
    this.tell = tell;
  }

  observe() {
    this.tell(
      [{ contentRect: { width: 440 } } as ResizeObserverEntry],
      this as unknown as ResizeObserver,
    );
  }

  disconnect() {
    return undefined;
  }
}

beforeEach(() => {
  vi.stubGlobal("ResizeObserver", FixedSize);
  showOn("laptop");
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
