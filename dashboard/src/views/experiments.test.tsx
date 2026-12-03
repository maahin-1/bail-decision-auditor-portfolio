// Case study, experiments and the Reliability selector, against the real built data file (run `python scripts/build_dashboard_data.py
// --experiments ...` first). These check that what is displayed is what the evidence says, and that the three populations stay apart.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { DataProvider } from "../data";
import { dataFetch, readData } from "../lib/testData";
import { probabilityForm, selectedFigures } from "../lib/reliabilityCopy";
import { num, pct } from "../lib/format";
import type { Bundle, Manifest } from "../types";

let bundle: Bundle;
let manifest: Manifest;
beforeAll(() => {
  bundle = JSON.parse(readData("bundle.json")) as Bundle;
  manifest = JSON.parse(readData("manifest.json")) as Manifest;
  vi.stubGlobal("fetch", dataFetch());
});
afterEach(cleanup);

async function show(path: string) {
  const view = render(
    <DataProvider>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </DataProvider>,
  );
  await waitFor(() => expect(view.container.querySelector("main h1")).not.toBeNull());
  return view.container;
}
const text = (c: HTMLElement) => c.textContent ?? "";

describe("Reliability selector", () => {
  const decision = () => bundle.reliability.decision;
  const select = (c: HTMLElement) => c.querySelector("select") as HTMLSelectElement;

  it("starts on the baseline and says so, with no separate comparison needed", async () => {
    const c = await show("/reliability");
    const base = decision().arms.find((a) => a.arm === decision().baseline_arm && a.form === "raw")!;
    const sel = c.querySelector("[data-selected-arm]")!.textContent!;
    expect(sel).toContain(`Brier score ${num(base.brier)}`);
    expect(c.querySelector("[data-baseline-comparison]")!.textContent).toContain("This is the baseline");
  });

  it("selecting a non-baseline arm changes the summary, the diagram name, the table and the sample count together", async () => {
    const c = await show("/reliability");
    const arm = decision().arms.find((a) => a.arm === "laya_ft" && a.form === "val_platt")!;
    const base = decision().arms.find((a) => a.arm === decision().baseline_arm && a.form === "raw")!;
    fireEvent.change(select(c), { target: { value: "laya_ft|val_platt" } });
    const figures = selectedFigures(arm, decision().split_sizes.test);
    const summary = c.querySelector("[data-selected-arm]")!.textContent!;
    expect(summary).toContain(figures.name);
    expect(summary).toContain(`Brier score ${num(arm.brier)}`);
    expect(summary).toContain(`calibration error ${num(arm.ece)}`);
    expect(summary).toContain(`macro-F1 ${num(arm.macro_f1)}`);
    expect(summary).toContain(`accuracy ${num(arm.accuracy, 2)}`);
    expect(summary).toContain(`on the ${figures.testCases} held-out cases`);
    expect(summary).toContain(`bins hold all ${figures.cases} of them`);
    expect(summary).not.toContain(`Brier score ${num(base.brier)}`);                          // the old defect: the baseline's figures under another model
    const comparison = c.querySelector("[data-baseline-comparison]")!.textContent!;
    expect(comparison).toContain("not the model shown");
    expect(comparison).toContain(`Brier score ${num(base.brier)}`);
    expect(c.querySelector('svg[role="img"][aria-label^="Reliability diagram"]')!.getAttribute("aria-label")).toContain(figures.name);
    expect(c.querySelector('svg[role="img"][aria-label^="Reliability diagram"]')!.getAttribute("aria-label")).toContain("recalibrated on the validation data");
    // the PLOT itself: every drawn dot is one of the selected arm's bins, with its own count, stated and observed rates (not the label alone)
    const dots = [...c.querySelectorAll('svg[role="img"][aria-label^="Reliability diagram"] circle title')].map((t) => t.textContent);
    const binText = (a: typeof arm) => a.reliability.map((b) => `Bin ${b.bin + 1}: ${b.n} cases, stated ${pct(b.mean_confidence)}, observed ${pct(b.observed_rate)}`);
    expect(dots).toEqual(binText(arm));
    expect(dots).not.toEqual(binText(base));
    fireEvent.click(within(c).getAllByRole("button", { name: "Show data" })[1]);
    const table = [...c.querySelectorAll("table")].find((t) => t.querySelector("caption")?.textContent?.startsWith("Reliability bins"))!;
    expect(table).toBeTruthy();
    expect(table.querySelector("caption")!.textContent).toContain(figures.name);
    const rows = [...table.querySelectorAll("tbody tr")];
    expect(rows.length).toBe(arm.reliability.length);
    expect(rows.reduce((n, r) => n + Number(r.querySelectorAll("td")[1].textContent), 0)).toBe(figures.cases);
    // row by row, the table's stated and observed rates are the selected arm's, which differ from the baseline's
    const tableRates = rows.map((r) => [r.querySelectorAll("td")[2].textContent, r.querySelectorAll("td")[3].textContent]);
    expect(tableRates).toEqual(arm.reliability.map((b) => [pct(b.mean_confidence, 1), pct(b.observed_rate, 1)]));
    expect(tableRates).not.toEqual(base.reliability.map((b) => [pct(b.mean_confidence, 1), pct(b.observed_rate, 1)]));
  });

  it("never calls a raw probability arm recalibrated, whichever arm is shown", () => {
    for (const arm of decision().arms) {
      const form = probabilityForm(arm);
      if (arm.form === "raw" && !["tfidf_lr_platt", "tfidf_lr_isotonic", "constant"].includes(arm.arm)) expect(form, `${arm.arm}|${arm.form}`).toContain("not recalibrated");
      if (arm.form === "val_platt") expect(form).toContain("recalibrated on the validation data");
    }
  });

  it("describes every arm with its own evidence: every arm's bins add up to the held-out count", () => {
    for (const arm of decision().arms) expect(selectedFigures(arm, decision().split_sizes.test).complete, `${arm.arm}|${arm.form}`).toBe(true);
  });
});

describe("technical case study", () => {
  it("has the five sections, the two actions, and keeps the three populations apart with figures read from the build", async () => {
    const c = await show("/case-study");
    const headings = [...c.querySelectorAll("main h2")].map((h) => h.textContent ?? "");
    for (const [n, name] of [[1, "Problem and scope"], [2, "Data and pipeline"], [3, "Experiments"], [4, "Findings and decisions"], [5, "Reproduction and contributions"]] as const) {
      expect(headings.some((h) => h.includes(`${n}.`) && h.includes(name)), name).toBe(true);
    }
    const links = [...c.querySelectorAll("main a")].map((a) => [a.textContent?.trim(), a.getAttribute("href")]);
    expect(links).toContainEqual(["Explore findings", "/larger"]);
    expect(links).toContainEqual(["Inspect ML experiments", "/experiments"]);
    const t = text(c);
    expect(t).toContain("Original audit, historical");
    expect(t).toContain("Current comparison, descriptive");
    expect(t).toContain("New benchmark, development");
    const larger = bundle.larger!;
    expect(t).toContain(larger.n_eligible.toLocaleString("en-US"));
    expect(t).toContain((larger.spread.point * 100).toFixed(1));
    expect(t).toContain(`${(larger.spread.ci_low * 100).toFixed(1)} to ${(larger.spread.ci_high * 100).toFixed(1)}`);
    expect(t).toContain(`${larger.gap_variants!.range.low.toFixed(1)} to ${larger.gap_variants!.range.high.toFixed(1)}`);
    expect(t).toContain(bundle.overview.total);
    expect(t).toContain(bundle.overview.eligible);
    expect(t).toContain(bundle.experiments!.benchmark.cohort.rows_admitted.toLocaleString("en-US"));
    expect(t).toContain("different quantities");
    expect(t).toContain("no causal reading");
    expect(t).toContain("No trained classifier, including the transformer, produces the court comparison");
  });

  it("does not lead with test counts or an accuracy badge, and discloses AI assistance without dividing the work", async () => {
    const c = await show("/case-study");
    const lead = text(c.querySelector("main")!).slice(0, 1500).toLowerCase();
    expect(lead).not.toMatch(/\btests? passed|\d[\d,]* tests\b|accuracy/);
    const t = text(c);
    expect(t).toContain("AI coding assistant");
    expect(t).toContain("does not divide the work");
    expect(t).not.toMatch(/human[- ]validated|verified legal|production[- ]deployed/i);
  });

  it("reports the three identities apart, in the technical detail", async () => {
    const c = await show("/case-study");
    const d = text(c);
    expect(d).toContain(bundle.meta.release.id);
    expect(d).toContain(bundle.experiments!.identity.experiments_id);
    expect(d).toContain(manifest.build_id);
    expect(d).toContain(`Application ${__APP_REVISION__}`);                                   // the app identity, separate from the data
  });
});

describe("experiments page", () => {
  const exp = () => bundle.experiments!;

  it("shows all three fixed models with fold means, spread, accuracy, proper scores and confusion matrices from the evidence", async () => {
    const c = await show("/experiments");
    const t = text(c);
    for (const m of exp().benchmark.models) {
      expect(t, m.label).toContain(m.label);
      expect(t).toContain(num(m.mean_macro_f1, 3));
      expect(t).toContain(num(m.mean_brier, 3));
      expect(t).toContain(num(m.mean_log_loss, 3));
      const table = c.querySelector(`table[aria-label="Combined out-of-fold confusion matrix, ${m.label}"]`)!;
      const cells = [...table.querySelectorAll("tbody td")].map((td) => Number((td.textContent ?? "").replace(/,/g, "")));
      expect(cells).toEqual(m.pooled.confusion.flat());
    }
    expect(t).toContain("Fold means: the three fixed models");
    expect(t).toContain("Combined out-of-fold results");                               // fold means and combined scores are separate sections
    expect(t).toContain("not a confidence interval");
    expect(t).toContain("Probabilities uncalibrated");
  });

  it("puts fold means in the fold-means table and combined scores in the combined table, never the other way round", async () => {
    // in the real run the two agree to three decimals, so the data are altered to tell them apart: combined scores set to marker values
    const marked = JSON.parse(JSON.stringify(bundle)) as Bundle;
    marked.experiments!.benchmark.models.forEach((m, i) => {
      m.pooled.macro_f1 = 0.111 + i / 100; m.pooled.brier = 0.222 + i / 100; m.pooled.log_loss = 0.333 + i / 100; m.pooled.accuracy = 0.444 + i / 100;
    });
    vi.stubGlobal("fetch", dataFetch({ "bundle.json": marked }));
    try {
      const c = await show("/experiments");
      const tableBy = (caption: string) => [...c.querySelectorAll("table")].find((t) => t.querySelector("caption")?.textContent === caption)!;
      const cells = (t: HTMLTableElement) => [...t.querySelectorAll("tbody tr")].map((r) => [...r.querySelectorAll("td")].map((td) => td.textContent ?? ""));
      const fold = cells(tableBy("Fold means and range across the five folds"));
      const pooled = cells(tableBy("Combined out-of-fold scores, every record held out once"));
      marked.experiments!.benchmark.models.forEach((m, i) => {
        const row = fold.find((r) => r[0] === m.label)!;
        expect(row).toContain(num(m.mean_macro_f1, 3));
        expect(row).toContain(num(m.mean_accuracy, 3));
        expect(row).toContain(num(m.mean_brier, 3));
        expect(row).toContain(num(m.mean_log_loss, 3));
        for (const marker of [0.111, 0.222, 0.333, 0.444]) expect(row).not.toContain(num(marker + i / 100, 3));
        const prow = pooled.find((r) => r[0] === m.label)!;
        for (const marker of [0.111, 0.222, 0.333, 0.444]) expect(prow).toContain(num(marker + i / 100, 3));
      });
    } finally {
      vi.stubGlobal("fetch", dataFetch());
    }
  });

  it("labels the champion provisional, with the margin, the same-fold caveat and no superiority claim", async () => {
    const c = await show("/experiments");
    const t = text(c);
    const s = exp().benchmark.selection;
    expect(t).toContain("Provisional champion");
    expect(t).toContain(`+${s.margin_over_runner_up.toFixed(5)}`);
    expect(s.margin_over_runner_up).toBeCloseTo(0.00834, 5);
    expect(t).toContain("same folds");
    expect(t).toContain("superiority is not established");
    expect(t).not.toMatch(/\bbest model\b|\boutperforms\b|\bstate of the art\b/i);
  });

  it("explains the training-majority baseline and the masking limit, and states the cohort", async () => {
    const t = text(await show("/experiments"));
    const cohort = exp().benchmark.cohort;
    expect(t).toContain("training-majority");
    expect(t).toContain("chosen from training labels");
    expect(t).toContain(String(cohort.masked_rows_with_decision_word));
    expect(t).toContain("does not make the input facts-only");
    expect(t).toContain(cohort.groups.toLocaleString("en-US"));
    expect(cohort.excluded[0].n).toBe(137);
    expect(t).toContain("Development / cross-validation");
    expect(t).toContain("A court, time or related-matter holdout");                    // listed under "Not available in this benchmark"
  });

  it("separates timings as single-machine measurements and reads them from the evidence", async () => {
    const t = text(await show("/experiments"));
    expect(t).toContain("single-machine wall-clock measurements");
    const b = exp().benchmark.models.find((m) => m.id.startsWith("B_"))!;
    expect(t).toContain(num(b.timing.mean_fit_seconds, 3));
    expect(t).toContain(num(exp().benchmark.final_refit.fit_seconds, 2));
  });

  it("reports the replay checks as two different things, one of them in-sample", async () => {
    const t = text(await show("/experiments"));
    expect(t).toContain("15 fold pipelines reproduce their held-out output");
    expect(t).toContain("Final refit reproduces its own recorded batch");
    expect(t).toContain("says nothing about unseen records");
  });

  it("switches views with pressed buttons, keeps the choice in the address, and keeps focus on the button", async () => {
    const c = await show("/experiments");
    const buttons = within(c).getAllByRole("button", { pressed: false });
    const historical = within(c).getByRole("button", { name: "Historical experiments" });
    expect(historical).toHaveAttribute("aria-pressed", "false");
    historical.focus();
    fireEvent.click(historical);
    expect(historical).toHaveAttribute("aria-pressed", "true");
    expect(document.activeElement).toBe(historical);
    const live = c.querySelector("[data-view-announcement]")!;
    expect(live.getAttribute("aria-live")).toBe("polite");
    expect(live.textContent).toBe("Showing Historical experiments");                       // the content swap is announced, focus stays put
    expect(text(c)).toContain("Four separate experiment groups, never one leaderboard");
    expect(buttons.length).toBeGreaterThan(0);
    fireEvent.click(within(c).getByRole("button", { name: "Leakage and robustness lab" }));
    expect(text(c)).toContain("Four input conditions, same task");
  });

  it("opens straight on a view named in the address", async () => {
    expect(text(await show("/experiments?view=lab"))).toContain("Three gates, judged separately");
    cleanup();
    expect(text(await show("/experiments?view=historical"))).toContain("Four separate experiment groups");
    cleanup();
    expect(text(await show("/experiments?view=nonsense"))).toContain("Fold means: the three fixed models");
  });

  it("changing the reliability model on the benchmark changes the summary and the table together", async () => {
    const c = await show("/experiments");
    const b = exp().benchmark.models.find((m) => m.id.startsWith("B_"))!;
    const picker = [...c.querySelectorAll("select")].find((s) => s.closest("figure"))!;
    fireEvent.change(picker, { target: { value: b.id } });
    const figure = picker.closest("figure")!;
    expect(figure.textContent).toContain(`Shown: ${b.label}`);
    expect(figure.textContent).toContain(`Brier score ${num(b.pooled.brier, 3)}`);
    expect(figure.querySelector("svg")!.getAttribute("aria-label")).toContain(b.label);
  });
});

describe("historical experiments", () => {
  it("keeps four groups apart, marks missing originals as summary-only and quotes nothing it did not verify", async () => {
    const c = await show("/experiments?view=historical");
    const t = text(c);
    const groups = bundle.experiments!.historical;
    expect(groups.map((g) => g.group)).toEqual(["InLegalBERT versus lexical classification", "Representation retrieval", "Decision calibration", "Head, tail and structured controls"]);
    for (const g of groups) {
      expect(t).toContain(g.group);
      expect(t).toContain(g.state_label);
      expect(g.comparability).toMatch(/not comparable with the development\/CV benchmark/i);
    }
    expect(groups[0].evidence_state).toBe("historical_summary_only");
    expect(groups[1].evidence_state).toBe("historical_summary_only");
    expect(groups[0].figures.map((f) => f.value)).toEqual([0.674, 0.715, 0.7]);
    expect(groups[2].figures[1].value).toBeCloseTo(0.69525, 4);
    expect(t).toContain("The .715 lexical score");
    expect(t).toContain("different experiments");
    expect(t).toContain("No missing figure was recreated");
  });
});

describe("leakage and robustness lab", () => {
  it("shows the four input conditions with their scores and the three gates from the saved ladder, not a new experiment", async () => {
    const c = await show("/experiments?view=lab");
    const t = text(c);
    const ladder = bundle.larger!.ladder;
    for (const m of ladder.models) expect(t).toContain(num(m.macro_f1, 3));
    expect(t).toContain("End of the order (control)");
    expect(t).toContain("Nothing here is a new experiment");
    expect(t).toContain("No facts-only score is claimed");
    expect(ladder.numerical_gate).toBe(true);
    expect(ladder.data_validity_gate).toBe(false);
    expect(ladder.claim_allowed).toBe(false);
    expect(t).toContain("Numerical bar: yes");
    expect(t).toContain("Data validity: no");
    expect(t).toContain("Claim allowed: no");
    expect(t).toContain("Claim not allowed");
    expect(t).toContain("The masked-summary benchmark is not facts-only either");
  });

  it("labels every illustration as an illustrative paraphrase, not a measured error, and uses no source text", async () => {
    const c = await show("/experiments?view=lab");
    const lab = bundle.experiments!.leakage_lab;
    expect(lab.illustrations.map((i) => i.title)).toEqual(["Mixed applications", "Ancillary relief versus the principal request", "Another accused's charges", "Appeal and bail inversion", "Sparse extraction"]);
    expect(lab.illustrations.every((i) => i.kind === "illustrative paraphrase")).toBe(true);
    expect(text(c)).toContain("not measured errors from a validated sample");
  });
});

describe("a build without the experiments summary", () => {
  it("says so on the page, offers no experiments link in the navigation and still serves the case study", async () => {
    const without = { ...bundle, experiments: null, meta: { ...bundle.meta, evidence: {} } };
    const { evidence, ...rest } = manifest;
    void evidence;
    vi.stubGlobal("fetch", dataFetch({ "bundle.json": without, "manifest.json": rest }));
    try {
      const c = await show("/experiments");
      expect(text(c)).toContain("This build has no experiments summary");
      expect(within(document.querySelector("aside") as HTMLElement).queryByRole("link", { name: "ML experiments" })).toBeNull();
      expect(within(document.querySelector("aside") as HTMLElement).getByRole("link", { name: "Technical case study" })).toBeTruthy();
      cleanup();
      expect(text(await show("/case-study"))).toContain("This build has no experiments summary");
    } finally {
      vi.stubGlobal("fetch", dataFetch());
    }
  });

  it("refuses a bundle whose experiments identity differs from the one its manifest records", async () => {
    const tampered = { ...manifest, evidence: { experiments: { ...manifest.evidence!.experiments!, id: "0000000000000000" } } };
    vi.stubGlobal("fetch", dataFetch({ "manifest.json": tampered }));
    try {
      render(<DataProvider><p>figures</p></DataProvider>);
      await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
      expect(screen.getByRole("alert").textContent).toMatch(/disagree about the benchmark results/);
      expect(screen.queryByText("figures")).toBeNull();
    } finally {
      vi.stubGlobal("fetch", dataFetch());
    }
  });
});

describe("the overview", () => {
  it("offers the case study prominently while keeping the research pages", async () => {
    const c = await show("/");
    const link = [...c.querySelectorAll("main a")].find((a) => a.getAttribute("href") === "/case-study")!;
    expect(link.textContent).toContain("Read the case study");
    expect(text(c)).toContain("The research pages below stay as they are");
    for (const to of ["/reliability", "/groups", ...(bundle.lookup ? ["/lookup"] : []), "/external"]) expect([...c.querySelectorAll("main a")].some((a) => a.getAttribute("href") === to), to).toBe(true);
  });
});
