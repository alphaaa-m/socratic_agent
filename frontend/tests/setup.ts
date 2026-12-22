import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";

import { afterAll, afterEach, beforeAll, vi } from "vitest";
import { server } from "./mocks/server";

class TestResizeObserver implements ResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

Object.defineProperty(globalThis, "ResizeObserver", {
  configurable: true,
  value: TestResizeObserver,
});

beforeAll(() => {
  server.listen({ onUnhandledRequest: "error" });
  const interceptedFetch = globalThis.fetch.bind(globalThis);
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
    interceptedFetch(new URL(String(input), window.location.href), init)
  );
});

afterEach(() => {
  cleanup();
  server.resetHandlers();
  vi.unstubAllEnvs();
});

afterAll(() => {
  server.close();
  vi.unstubAllGlobals();
});
