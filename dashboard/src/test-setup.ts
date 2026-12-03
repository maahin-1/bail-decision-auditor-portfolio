import "@testing-library/jest-dom/vitest";

// jsdom has no matchMedia: report "no preference" as false so the entrance animation is skipped in tests.
if (!window.matchMedia) {
  window.matchMedia = ((query: string) => ({
    matches: false, media: query, onchange: null, addEventListener() {}, removeEventListener() {},
    addListener() {}, removeListener() {}, dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia;
}

// jsdom may not expose WebCrypto; the loader hashes every data file, so give tests the Node implementation.
import { webcrypto } from "node:crypto";
if (!globalThis.crypto?.subtle) Object.defineProperty(globalThis, "crypto", { value: webcrypto, configurable: true });
