// In the public snapshot the record references under a region's figure are removed. The page must say so, not drop the card silently,
// and the historical page must say its saved result files are not in this repository. Skipped, and reported as skipped, on the full local release.
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { DataProvider } from "../data";
import { capabilities, dataFetch, readData } from "../lib/testData";

const has = capabilities();
const isPublic = has.profile === "public";

beforeAll(() => {
  vi.stubGlobal("fetch", dataFetch());
});
afterEach(cleanup);

function app(path: string) {
  return render(
    <DataProvider>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </DataProvider>,
  );
}

describe.skipIf(!isPublic)("public snapshot notes", () => {
  it("a region page says its list of decided cases was removed", async () => {
    const slug = (JSON.parse(readData("bundle.json")) as { regions: { tested: { slug: string }[] } }).regions.tested[0].slug;
    app(`/regions/${slug}`);
    await waitFor(() => expect(document.querySelector("[data-record-references-removed]")).not.toBeNull());
    expect(screen.queryByText("Case references")).toBeNull();
    expect(document.querySelector("[data-record-references-removed]")?.textContent).toMatch(/removed/);
  });

  it("the historical view says its saved result files are in the private research tree", async () => {
    app("/experiments?view=historical");
    await waitFor(() => expect(document.querySelector("[data-public-evidence-note]")).not.toBeNull());
    expect(document.querySelector("[data-public-evidence-note]")?.textContent).toMatch(/private research tree/);
  });
});

describe.skipIf(isPublic)("full local release", () => {
  it.skipIf(!has.recordReferences)("a region page lists the decided cases and shows no removal note", async () => {
    const tested = (JSON.parse(readData("bundle.json")) as { regions: { tested: { slug: string; cases?: unknown[] }[] } }).regions.tested;
    app(`/regions/${tested.find((r) => (r.cases?.length ?? 0) > 0)!.slug}`);
    await waitFor(() => expect(screen.getByText("Decided cases in this comparison")).toBeTruthy());
    expect(document.querySelector("[data-record-references-removed]")).toBeNull();
  });
});
