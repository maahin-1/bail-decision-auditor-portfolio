import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "./App";
import { DataProvider } from "./data";
import { DataTable } from "./components/ui";
import { DivergingBars } from "./components/charts/DivergingBars";
import { DecisionBars } from "./components/charts/DecisionBars";
import { AdjustedRates } from "./components/charts/AdjustedRates";
import { armName } from "./lib/format";
import type { Bundle, DecisionArm, LargerCourt, OrdersDoc } from "./types";
import { capabilities, dataFetch, readData, type DataName } from "./lib/testData";

afterEach(cleanup);
const has = capabilities();

const item = (name: string, diff: number, status = "not flagged") => ({ key: name, name, n: 50, diff, status, statusLabel: status });

describe("DivergingBars", () => {
  it("puts a negative gap left of centre and a positive gap right of centre, and describes both in words", () => {
    render(<MemoryRouter><DivergingBars items={[item("Lower", -8), item("Higher", 12, "robust")]} /></MemoryRouter>);
    const rows = screen.getAllByRole("listitem");
    expect(rows[0]).toHaveAttribute("aria-label", expect.stringContaining("−8.0 points"));
    expect(rows[1]).toHaveAttribute("aria-label", expect.stringContaining("+12.0 points"));
    const bars = (row: HTMLElement) => [...row.querySelectorAll<HTMLElement>("span[style*='width']")].filter((e) => e.style.outline);
    const lower = bars(rows[0])[0], higher = bars(rows[1])[0];
    expect(parseFloat(lower.style.left) + parseFloat(lower.style.width)).toBeCloseTo(50, 5); // ends at the zero line
    expect(parseFloat(higher.style.left)).toBe(50);                                           // starts at the zero line
    expect(lower.className).toContain("hatch");                                                // not flagged: hatched
    expect(higher.className).not.toContain("hatch");                                           // flagged: solid
  });
});

const arm = (name: string, form: "raw" | "val_platt", difference: number, lo: number, hi: number): DecisionArm => ({
  arm: name, form, brier: 0.2, log_loss: 0.6, ece: 0.05, macro_f1: 0.6, accuracy: 0.6, reliability: [],
  vs_baseline: { difference, ci_low: lo, ci_high: hi }, verdict: "no improvement",
});

describe("DecisionBars", () => {
  it("states in words whether each model meets the bar and flags one outside the plotted window", () => {
    render(<DecisionBars target={0.01} arms={[arm("laya_ft", "val_platt", -0.037, -0.068, -0.006), arm("laya_zero", "raw", -0.322, -0.39, -0.25), arm("tfidf_lr_isotonic", "raw", 0.02, 0.005, 0.03)]} />);
    const text = document.body.textContent ?? "";
    expect(text).toContain("off scale");
    expect(screen.getAllByText(/^does not meet the bar/).length).toBe(2);
    expect(screen.getAllByText(/^meets the bar$/).length).toBe(1);
  });
});

describe("armName", () => {
  it("labels released-versus-recalibrated only for the open model", () => {
    expect(armName("laya_ft", "raw")).toContain("as released");
    expect(armName("laya_ft", "val_platt")).toContain("recalibrated on validation data");
    expect(armName("tfidf_lr_platt", "raw")).not.toContain("as released");
  });
});

const court = (name: string, adjusted: number, lo: number, hi: number, crude = adjusted): LargerCourt =>
  ({ name, n: 1000, n_in_support: 500, share_in_support: 0.5, crude_rate: crude, adjusted_rate: adjusted, ci_low: lo, ci_high: hi });

describe("AdjustedRates", () => {
  it("describes each court in words and keeps the interval around the adjusted rate", () => {
    render(<AdjustedRates courts={[court("Alpha", 0.9, 0.88, 0.92, 0.85), court("Beta", 0.6, 0.55, 0.65)]} />);
    const rows = screen.getAllByRole("listitem");
    expect(rows[0]).toHaveAttribute("aria-label", expect.stringContaining("adjusted grant rate 90.0%"));
    expect(rows[0]).toHaveAttribute("aria-label", expect.stringContaining("interval 88.0% to 92.0%"));
    expect(rows[0]).toHaveAttribute("aria-label", expect.stringContaining("crude rate 85.0%"));
    expect(rows[1]).toHaveAttribute("aria-label", expect.stringContaining("500 of 1,000 orders in the comparison"));
  });
});

describe("DataTable sorting", () => {
  it("sorts numerically, not as text, and reports aria-sort", () => {
    const rows = [{ k: "a", n: 9 }, { k: "b", n: 100 }, { k: "c", n: 20 }];
    render(<DataTable caption="t" rowKey={(r) => r.k} rows={rows} columns={[{ key: "n", label: "N", align: "n", render: (r) => r.n, sort: (r) => r.n }]} />);
    const order = () => screen.getAllByRole("row").slice(1).map((r) => r.textContent);
    fireEvent.click(screen.getByRole("button", { name: /N/ }));
    expect(order()).toEqual(["9", "20", "100"]);
    expect(screen.getByRole("columnheader", { name: /N/ })).toHaveAttribute("aria-sort", "ascending");
    fireEvent.click(screen.getByRole("button", { name: /N/ }));
    expect(order()).toEqual(["100", "20", "9"]);
  });
});

// ---- app-level behaviour on the real data file
const read = (name: DataName) => readData(name);

function Where() {
  const l = useLocation();
  return <output data-testid="where">{l.pathname + l.search}</output>;
}

async function app(path: string) {
  vi.stubGlobal("fetch", dataFetch());
  const view = render(
    <DataProvider>
      <MemoryRouter initialEntries={[path]}>
        <Routes><Route path="*" element={<><AppRoutes /><Where /></>} /></Routes>
      </MemoryRouter>
    </DataProvider>,
  );
  await screen.findByRole("main");
  return view;
}

describe("app behaviour", () => {
  it.skipIf(!has.lookup)("opens the lookup for the court named by a coverage-map square", async () => {
    const bundle = JSON.parse(read("bundle.json")) as Bundle;
    const [key] = Object.keys(bundle.lookup!.cells).filter((k) => { const p = k.split("|"); return p[1] !== "*" && p[2] === "*" && p[3] === "*"; });
    const [category, court] = key.split("|");
    await app("/lookup");
    const square = screen.getByRole("button", { name: new RegExp(`^${category}, ${court.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}: \\d+ cases`) });
    fireEvent.click(square);
    const url = new URLSearchParams(screen.getByTestId("where").textContent!.split("?")[1]);
    expect(url.get("category")).toBe(category);
    expect(url.get("court")).toBe(court);
    expect(screen.getByRole("region", { name: "Lookup result" }).textContent).toContain(`${bundle.lookup!.cells[key].n.toLocaleString("en-US")} comparable decided cases`);
  });

  it.skipIf(!has.lookup)("shows the exact figures from the data file for a chosen cell", async () => {
    const bundle = JSON.parse(read("bundle.json")) as Bundle;
    const [key, cell] = Object.entries(bundle.lookup!.cells).find(([k, c]) => k.split("|")[1] === "*" && c.n > 30)!;
    const [category] = key.split("|");
    await app(`/lookup?category=${encodeURIComponent(category)}`);
    const heading = within(screen.getByRole("region", { name: "Lookup result" })).getByRole("heading", { level: 2 });
    expect(heading.textContent).toBe(`Of ${cell.n.toLocaleString("en-US")} comparable decided cases, ${cell.grants.toLocaleString("en-US")} were granted bail.`);
  });

  it("opens the larger data page with its warning, the court table and the invalid-evidence note", async () => {
    const bundle = JSON.parse(read("bundle.json")) as Bundle;
    expect(bundle.larger).not.toBeNull();
    const view = await app("/larger");
    const text = view.container.textContent ?? "";
    expect(text).toContain("Read this first");
    expect(text).toContain("no human has read these orders");
    expect(text).toContain("model-validated");
    expect(text).toContain(bundle.larger!.courts[0].name);
    expect(text).toContain("Year-resampled interval");
    expect(bundle.larger!.courts.map((c) => c.name)).toContain("Jharkhand");
    expect(bundle.larger!.courts.length).toBe(4);
    expect(text).toContain("rule-recovered");
    expect(text).toContain("recorded and rule-recovered outcomes");
    expect(bundle.larger!.courts.every((c) => (c.labelled_share ?? 0) >= 0.7)).toBe(true);
    expect(text).toContain("Sensitivity check: bail type read strictly");
    expect(text).toContain("not comparable");
    expect(text).toContain("Do not read the gap as a difference between courts");
    expect(text).toContain("Orders with a recorded outcome");
    const shares = bundle.larger!.wider!.courts.map((c) => c.labelled_share);
    expect(shares.every((s) => typeof s === "number" && s > 0 && s <= 1)).toBe(true);   // the column must carry real numbers, not zeros
    expect(text).toContain(`${Math.round(Math.min(...(shares as number[])) * 100)}%`);
    const sel = bundle.larger!.selection;
    expect(sel).not.toBeNull();
    expect(text).toContain("What the orders without a recorded outcome look like");
    expect(sel!.courts.length).toBe(bundle.larger!.wider!.courts.length);
    expect(sel!.courts.every((c) => c.n_sample > 0 && c.corrected_rate >= c.ci_low && c.corrected_rate <= c.ci_high)).toBe(true);
    expect(text).toContain(`${(sel!.spread.corrected * 100).toFixed(1)} points once the sampled orders are counted`);
    expect(text).toContain(`${(sel!.courts[0].corrected_rate * 100).toFixed(1)}%`);
    expect(text).toContain("not adjusted for offense type");
    expect(text).toContain("Not valid evidence");
    const gv = bundle.larger!.gap_variants;
    expect(gv).toBeTruthy();
    expect(text).toContain("How much the gap depends on how it is adjusted");
    expect(text).toContain(`from ${gv!.range.low.toFixed(1)} to ${gv!.range.high.toFixed(1)} points`);
    expect(gv!.range.high - gv!.range.low).toBeGreaterThan(4);   // the panel exists because the range is wide; if it ever narrows, reword the card
    const rr = bundle.larger!.reread;
    expect(rr).toBeTruthy();
    expect(text).toContain("Section-reader fix: effect on the comparison");
    expect(text).toContain(`from ${rr!.gap.main_before.toFixed(1)} to ${rr!.gap.main_after.toFixed(1)} points`);
    expect(Math.abs(rr!.gap.main_after - rr!.gap.main_before)).toBeLessThan(rr!.line_points);
    expect(Math.abs(rr!.gap.strict_after - rr!.gap.strict_before)).toBeLessThan(rr!.line_points);
    expect(text.toLowerCase()).not.toMatch(/inconsistent court|unfair|biased/);
    expect(within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", { name: /Larger data set/ })).toBeInTheDocument();
  });

  it.skipIf(!has.orders)("lists at most 20 orders for a group of enough orders, each with a safe external link and no case number text", async () => {
    const doc = JSON.parse(read("orders.json")) as OrdersDoc;
    const counts = new Map<string, number>();
    for (const r of doc.rows) counts.set(`${r[0]}|${r[1]}|${r[2]}`, (counts.get(`${r[0]}|${r[1]}|${r[2]}`) ?? 0) + 1);
    const [key, n] = [...counts.entries()].find(([, c]) => c > 30)!;
    const [c, k, b] = key.split("|").map(Number);
    const q = new URLSearchParams({ court: doc.dicts.courts[c], category: doc.dicts.categories[k], bail: doc.dicts.bail_types[b] });
    await app(`/orders?${q}`);
    const result = await screen.findByRole("region", { name: "Orders result" });
    await waitFor(() => expect(result.textContent).toContain(`${n.toLocaleString("en-US")} comparable decided orders`));
    const links = [...result.querySelectorAll("a[data-order-link]")];
    expect(links.length).toBe(20);
    for (const a of links) {
      expect(a.getAttribute("href")!.startsWith(`${doc.base_url}/data/pdf/`)).toBe(true);
      expect(a.getAttribute("rel")).toBe("noopener noreferrer");
      expect(a.getAttribute("target")).toBe("_blank");
    }
    expect(result.textContent).not.toMatch(/[A-Z]{4}\d{9,}/);          // no case-number-like token is displayed
  });

  it.skipIf(!has.orders)("says insufficient data and lists nothing when a group is below the minimum size", async () => {
    const doc = JSON.parse(read("orders.json")) as OrdersDoc;
    const counts = new Map<string, number>();
    for (const r of doc.rows) counts.set(`${r[0]}|${r[1]}|${r[2]}`, (counts.get(`${r[0]}|${r[1]}|${r[2]}`) ?? 0) + 1);
    const [key] = [...counts.entries()].find(([, c]) => c > 0 && c < doc.min_cell)!;
    const [c, k, b] = key.split("|").map(Number);
    const q = new URLSearchParams({ court: doc.dicts.courts[c], category: doc.dicts.categories[k], bail: doc.dicts.bail_types[b] });
    await app(`/orders?${q}`);
    const result = await screen.findByRole("region", { name: "Orders result" });
    await waitFor(() => expect(result.textContent).toContain("Insufficient data"));
    expect(result.querySelectorAll("a[data-order-link]").length).toBe(0);
  });

  it.skipIf(has.lookup)("says plainly that the lookup and the orders are not in a build that leaves them out, and invents nothing", async () => {
    const lookup = await app("/lookup");
    const text = lookup.container.textContent ?? "";
    expect(text).toContain("This page is not part of this build");
    expect(text).toContain("Nothing has been made up to fill the gap");
    expect(lookup.container.querySelectorAll("select, table").length).toBe(0);
    cleanup();
    const orders = await app("/orders");
    expect(orders.container.textContent).toContain("This page is not part of this build");
    expect(orders.container.querySelectorAll("a[data-order-link]").length).toBe(0);
    expect(within(screen.getByRole("navigation", { name: "Main" })).queryByRole("link", { name: /Precedent lookup|Precedent orders/ })).toBeNull();
  });

  it("moves focus to the main content from the skip link without leaving the page", async () => {
    await app("/");
    fireEvent.click(screen.getByText("Skip to content"));
    expect(document.activeElement).toBe(screen.getByRole("main"));
    expect(screen.getByTestId("where").textContent).toBe("/");
  });
});
