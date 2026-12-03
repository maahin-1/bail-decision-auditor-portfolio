import { describe, expect, it } from "vitest";
import type { Lookup } from "../types";
import { categories, courtsFor, coverage, keyOf, resolve, sectionsFor, sentence } from "./lookup";

const lk: Lookup = {
  min_cell: 5, any: "*", separator: "|", bands: ["under_6m", "6_12m", "over_12m", "not_recorded"],
  cases: [
    { id: "a", court: "Court A", year: 2015, outcome: "granted" },
    { id: "b", court: null, year: null, outcome: "denied" },
  ],
  n_decided: 20, n_placed: 18,
  cells: {
    "Murder|*|*|*": { n: 9, grants: 7, low: 0.45, high: 0.94, idx: [0, 1] },
    "Murder|Court A|*|*": { n: 6, grants: 4, low: 0.3, high: 0.9, idx: [0] },
    "Murder|*|*|302": { n: 9, grants: 7, low: 0.45, high: 0.94, idx: [0, 1] },
    "Theft or Robbery|*|*|*": { n: 12, grants: 8, low: 0.4, high: 0.85, idx: [1] },
    "Theft or Robbery|Court B|*|*": { n: 7, grants: 5, low: 0.4, high: 0.9, idx: [1] },
  },
};
const all = { category: "Murder", court: "*", band: "*", section: "*" };

describe("lookup", () => {
  it("builds keys with the bundle separator", () => {
    expect(keyOf(lk, all)).toBe("Murder|*|*|*");
  });
  it("lists categories, courts and sections that have enough cases", () => {
    expect(categories(lk)).toEqual(["Murder", "Theft or Robbery"]);
    expect(courtsFor(lk, "Murder")).toEqual([{ court: "Court A", n: 6 }]);
    expect(sectionsFor(lk, "Murder")).toEqual([{ section: "302", n: 9 }]);
    expect(courtsFor(lk, "Theft or Robbery")).toEqual([{ court: "Court B", n: 7 }]);
  });
  it("resolves a present cell and treats an absent one as insufficient", () => {
    const ok = resolve(lk, all);
    expect(ok.status).toBe("ok");
    if (ok.status === "ok") expect(ok.cases).toHaveLength(2);
    expect(resolve(lk, { ...all, court: "Court Z" }).status).toBe("insufficient");
    expect(resolve(lk, { ...all, band: "under_6m" }).status).toBe("insufficient");
  });
  it("refuses a cell below the minimum even if one is present", () => {
    const bad: Lookup = { ...lk, cells: { ...lk.cells, "Murder|Court A|under_6m|*": { n: 3, grants: 2, low: 0.2, high: 0.9, idx: [0] } } };
    expect(resolve(bad, { ...all, court: "Court A", band: "under_6m" }).status).toBe("insufficient");
  });
  it("builds a coverage map from category x court cells only", () => {
    const cov = coverage(lk);
    expect(cov.courts).toEqual(["Court B", "Court A"]);
    expect(cov.n.get("Murder|Court A")).toBe(6);
    expect(cov.n.has("Murder|Court B")).toBe(false);
  });
  it("words the result at the comparable-cases level", () => {
    expect(sentence(lk.cells["Murder|*|*|*"])).toBe("Of 9 comparable decided cases, 7 were granted bail.");
  });
});
