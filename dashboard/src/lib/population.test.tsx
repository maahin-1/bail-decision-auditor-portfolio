// The Larger page must say who is counted and that the cancellation screen is a rule, not a verification.
import { cleanup, render, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { DataProvider } from "../data";
import type { Bundle } from "../types";
import { dataFetch, readData } from "./testData";

let bundle: Bundle;
beforeAll(() => {
  bundle = JSON.parse(readData("bundle.json")) as Bundle;
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function larger(mutate: (b: Bundle) => void = () => {}) {
  const copy = JSON.parse(JSON.stringify(bundle)) as Bundle;
  mutate(copy);
  vi.stubGlobal("fetch", dataFetch({ "bundle.json": copy }));
  const view = render(
    <DataProvider>
      <MemoryRouter initialEntries={["/larger"]}>
        <AppRoutes />
      </MemoryRouter>
    </DataProvider>,
  );
  await waitFor(() => expect(view.container.querySelector("main")).not.toBeNull());
  return view;
}

describe("who is counted", () => {
  it("states the policy, the three readings and that the population is not verified merits-only", async () => {
    const view = await larger();
    const card = view.container.querySelector("[data-population]");
    expect(card?.getAttribute("data-population")).toBe("cancellation_screened");
    const text = card?.textContent ?? "";
    expect(text).toContain("not verified merits-only");
    expect(text).toContain("different populations, not equivalent ones");
    expect(bundle.larger?.population?.readings.map((r) => r.key)).toEqual(["earlier", "screened", "includes_unknown"]);
  });

  it("never describes the screened population as verified", async () => {
    const view = await larger();
    expect(view.container.textContent).not.toMatch(/verified merits (only|bail)(?!-)/i);
  });

  it("shows no population card when the build carries none", async () => {
    const view = await larger((b) => {
      b.larger!.population = null;
    });
    expect(view.container.querySelector("[data-population]")).toBeNull();
  });
});
