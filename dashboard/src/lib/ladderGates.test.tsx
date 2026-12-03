// A numerical pass of the classifier ladder must never be shown as valid evidence while its validity gate fails.
import { cleanup, render, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { DataProvider } from "../data";
import type { Bundle } from "../types";
import { dataFetch, readData, type DataName } from "./testData";

const read = (name: DataName) => readData(name);
let bundle: Bundle;

beforeAll(() => {
  bundle = JSON.parse(read("bundle.json")) as Bundle; // run `python scripts/build_dashboard_data.py` first
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function larger(mutate: (b: Bundle) => void) {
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
  return view.container.textContent ?? "";
}

describe("the classifier ladder card", () => {
  it("in the built data: numerical bar met, evaluation not valid, claim not allowed", async () => {
    const text = await larger(() => {});
    expect(bundle.larger?.ladder.numerical_gate).toBe(true);
    expect(bundle.larger?.ladder.claim_allowed).toBe(false);
    expect(text).toContain("Not valid evidence");
    expect(text).not.toContain("Assessed as valid evidence");
    expect(text).toContain("They do not show that the facts of an order drive its outcome");
  });

  it("never shows a numerical pass as valid evidence when the validity gate fails", async () => {
    const text = await larger((b) => {
      const l = b.larger!.ladder;
      l.numerical_gate = true;
      l.data_validity_gate = false;
      l.claim_allowed = false;
    });
    expect(text).toContain("Not valid evidence");
    expect(text).not.toContain("Assessed as valid evidence");
  });

  it("treats a missing assessment as not valid, not as approval", async () => {
    const text = await larger((b) => {
      const l = b.larger!.ladder;
      l.numerical_gate = true;
      l.data_validity_gate = null;
      l.claim_allowed = false;
      l.validity_reasons = ["No validity assessment is recorded for this result, so no claim is allowed."];
    });
    expect(text).toContain("Not valid evidence");
    expect(text).toContain("not assessed");
    expect(text).not.toContain("Assessed as valid evidence");
  });

  it("shows the assessed-valid wording only when both gates pass", async () => {
    const text = await larger((b) => {
      const l = b.larger!.ladder;
      l.numerical_gate = true;
      l.data_validity_gate = true;
      l.claim_allowed = true;
      l.validity_reasons = [];
    });
    expect(text).toContain("Assessed as valid evidence");
  });
});
