// The 30-order minimum is described as a display rule, not as a confidentiality guarantee.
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
  vi.stubGlobal("fetch", dataFetch());
});
afterEach(cleanup);

describe("scope of the minimum", () => {
  it("the data carries the statement and it says display rule and not a confidentiality guarantee", () => {
    expect(bundle.similar?.scope).toMatch(/display rule/);
    expect(bundle.similar?.scope).toMatch(/not a confidentiality guarantee/);
    expect(bundle.similar?.scope).toMatch(/public court records/);
  });

  it("the page shows the statement in its lawyer layer and makes no claim that small groups cannot be recovered", async () => {
    const view = render(
      <DataProvider>
        <MemoryRouter initialEntries={["/similar"]}>
          <AppRoutes />
        </MemoryRouter>
      </DataProvider>,
    );
    await waitFor(() => expect(view.container.querySelector("[data-scope]")).not.toBeNull());
    const text = view.container.textContent ?? "";
    expect(view.container.querySelector("[data-scope]")?.textContent).toContain("display rule");
    expect(text.toLowerCase()).not.toMatch(/cannot be recovered|can never be|fully protected|guaranteed private/);
  });
});
