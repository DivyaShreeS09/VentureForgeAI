import "@testing-library/jest-dom";
import { expect } from "vitest";
import { toHaveNoViolations } from "jest-axe";
import { loadTranslations } from "../src/context/LanguageContext";

// Every primitive must have zero axe-core violations.
expect.extend(toHaveNoViolations);

// Fetched on demand in the browser; loaded up front here so tests can switch language at once.
await loadTranslations();

// jsdom has no IntersectionObserver; every real browser does.
if (typeof globalThis.IntersectionObserver === "undefined") {
  class IntersectionObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  // @ts-expect-error -- minimal stub; real browsers provide the full interface.
  globalThis.IntersectionObserver = IntersectionObserverStub;
}

// Nor ResizeObserver.
if (typeof globalThis.ResizeObserver === "undefined") {
  class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  // @ts-expect-error -- minimal stub; real browsers provide the full interface.
  globalThis.ResizeObserver = ResizeObserverStub;
}

// Nor media: playing only reports "not implemented", and axe would wait 10 s for a film to load.
HTMLMediaElement.prototype.play = () => Promise.resolve();
HTMLMediaElement.prototype.pause = () => undefined;
Object.defineProperty(HTMLMediaElement.prototype, "readyState", { get: () => 1 });
