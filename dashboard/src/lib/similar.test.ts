import { describe, expect, it } from "vitest";
import type { Similar } from "../types";
import { bailLabel, bailNote, categoryNote, categoryOption, categoryPlain, cellFor, defaultPick, ordersLink, outOf100, peers, range100, resolvePick, rowNotes, wobbles } from "./similar";

const s: Similar = {
  min_cell: 30, either: "*", separator: "|", label: "L", status: "S", scope: "display rule", caveats: [], years: [2020, 2025], rule_sample: { n: 150, granted: 150 },
  courts: [{ name: "Alpha", labelled_share: 0.83 }, { name: "Kerala", labelled_share: 0.72 }],
  categories: ["Murder", "Theft or Robbery"], bail_types: ["Regular", "Anticipatory"],
  cells: {
    "Alpha|Theft or Robbery|*": { n: 200, grants: 170, low: 0.794, high: 0.893 },
    "Alpha|Theft or Robbery|Regular": { n: 120, grants: 100, low: 0.75, high: 0.89 },
    "Kerala|Theft or Robbery|*": { n: 90, grants: 66, low: 0.633, high: 0.82, strict: { n: 40, grants: 28 }, recorded_only: { n: 50, grants: 33 }, rule_n: 40 },
    "Kerala|Murder|*": { n: 70, grants: 50, low: 0.6, high: 0.8, strict_small: true, recorded_small: true },
    "Alpha|Murder|*": { n: 40, grants: 39, low: 0.87, high: 0.99 },
  },
  gap: { low: 8.6, high: 25.4, main: 12.1 },
};

describe("similar", () => {
  it("rounds a share to whole numbers out of 100 and widens the range outward", () => {
    expect(outOf100(s.cells["Alpha|Theft or Robbery|*"])).toBe(85);
    expect(range100(s.cells["Alpha|Theft or Robbery|*"])).toEqual([79, 90]);
  });

  it("never rounds a share to 0 or 100 unless the count really is none or all", () => {
    expect(outOf100({ grants: 617, n: 620 })).toBe(99);
    expect(outOf100({ grants: 3, n: 620 })).toBe(1);
    expect(outOf100({ grants: 620, n: 620 })).toBe(100);
    expect(outOf100({ grants: 0, n: 40 })).toBe(0);
  });

  it("finds a cell, and returns null (never zero) for a missing one", () => {
    expect(cellFor(s, { court: "Alpha", category: "Theft or Robbery", bail: "*" })!.n).toBe(200);
    expect(cellFor(s, { court: "Alpha", category: "Murder", bail: "Regular" })).toBeNull();
  });

  it("lists every court for the same group, in data order, with null where no number is shown", () => {
    const rows = peers(s, { court: "Alpha", category: "Theft or Robbery", bail: "Regular" });
    expect(rows.map((r) => r.court)).toEqual(["Alpha", "Kerala"]);
    expect(rows[0].cell!.n).toBe(120);
    expect(rows[1].cell).toBeNull();
  });

  it("tags a court's row when its figure rests on a guessed bail type or a label rule, even if the count is withheld", () => {
    expect(rowNotes(s.cells["Kerala|Theft or Robbery|*"])).toEqual(["kerala", "jharkhand"]);
    expect(rowNotes(s.cells["Kerala|Murder|*"])).toEqual(["kerala", "jharkhand"]);
    expect(rowNotes(s.cells["Alpha|Murder|*"])).toEqual([]);
    expect(rowNotes(null)).toEqual([]);
  });

  it("links to the orders page with the same choices, leaving bail out for either", () => {
    expect(ordersLink({ court: "Alpha", category: "Theft or Robbery", bail: "*" })).toBe("/orders?court=Alpha&category=Theft+or+Robbery");
    expect(ordersLink({ court: "Alpha", category: "Murder", bail: "Regular" })).toContain("bail=Regular");
  });

  it("names only the wobbles the data supports, and flags a withheld sub-figure without a number", () => {
    const plain = wobbles(s, { court: "Alpha", category: "Theft or Robbery", bail: "*" }, s.cells["Alpha|Theft or Robbery|*"]).map((w) => w.kind);
    expect(plain).toEqual(["clear", "gap", "computers"]);
    const kerala = wobbles(s, { court: "Kerala", category: "Theft or Robbery", bail: "*" }, s.cells["Kerala|Theft or Robbery|*"]);
    expect(kerala.map((w) => w.kind)).toEqual(["clear", "kerala", "jharkhand", "gap", "computers"]);
    expect(kerala.find((w) => w.kind === "kerala")).toMatchObject({ rate: 70, n: 40 });
    const small = wobbles(s, { court: "Kerala", category: "Murder", bail: "*" }, s.cells["Kerala|Murder|*"]).map((w) => w.kind);
    expect(small).toEqual(["clear", "keralaSmall", "jharkhandSmall", "gap", "computers"]);
  });

  it("rounds the gap range outward, like the interval", () => {
    const gap = wobbles(s, { court: "Alpha", category: "Murder", bail: "*" }, s.cells["Alpha|Murder|*"]).find((w) => w.kind === "gap");
    expect(gap).toMatchObject({ low: 8, high: 26 });
  });

  it("starts on a choice that has a number, and ignores values the data does not know", () => {
    expect(cellFor(s, defaultPick(s))).not.toBeNull();
    const bad = resolvePick(s, (n) => ({ court: "Nowhere", category: "<script>", bail: "Other" })[n] ?? null);
    expect(bad).toEqual(defaultPick(s));
    expect(resolvePick(s, (n) => ({ court: "Kerala", category: "Murder", bail: "Regular" })[n] ?? null)).toEqual({ court: "Kerala", category: "Murder", bail: "Regular" });
  });

  it("lists the official names, describes offences as accusations beneath, and keeps the choice text short", () => {
    expect(categoryOption("Narcotics")).toBe("Narcotics");
    expect(categoryNote("Narcotics")).toBe("Said to have had or sold illegal drugs.");
    expect(categoryNote("Others")).toBe("");
    expect(categoryPlain("Murder")).toContain("said to have");
    expect(bailLabel("Anticipatory")).toBe("Anticipatory bail");
    expect(bailLabel("*")).toBe("Both kinds together");
    expect(bailNote("Regular")).not.toMatch(/anticipatory/i);
  });
});
