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

beforeEach(() => {
  showOn("laptop");
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
