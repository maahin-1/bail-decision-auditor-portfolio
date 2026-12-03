// FR-6 / FR-7 guardrails, run against the real built data file and every route and lookup combination.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "./App";
import { DataProvider } from "./data";
import { outOf100 } from "./lib/similar";
import { PAGE_ROUTES, PAGE_STATES } from "./routes";
import type { Bundle } from "./types";
import { capabilities, dataFetch, readData, type DataName } from "./lib/testData";

const read = (name: DataName) => readData(name);
const has = capabilities();
let bundle: Bundle;

const FORBIDDEN = ["likely to", "will be granted", "will be denied", "your case", "your client", "this case",
  "predict", "probability of bail", "will get bail", "you should", "chance of getting bail"];

beforeAll(() => {
  bundle = JSON.parse(read("bundle.json")) as Bundle; // run `python scripts/build_dashboard_data.py` first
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
  await waitFor(() => expect(view.container.querySelector("main")).not.toBeNull());
  return view.container;
}

function audit(container: HTMLElement, where: string) {
  const attributes = [...container.querySelectorAll("[aria-label],[title],[alt]")]
    .map((e) => [e.getAttribute("aria-label"), e.getAttribute("title"), e.getAttribute("alt")].join(" "))
    .join(" ");
  const text = `${container.textContent ?? ""} ${attributes}`.toLowerCase();
  for (const phrase of FORBIDDEN) expect(text, `${where}: forbidden phrase "${phrase}"`).not.toContain(phrase);
  const typed = container.querySelectorAll(
    'textarea, [contenteditable]:not([contenteditable="false"]), input:not([type="hidden"]):not([type="checkbox"]):not([type="radio"])',
  );
  expect(typed.length, `${where}: free-text control present`).toBe(0);
  expect(container.querySelectorAll("form[action], form[method]").length, `${where}: submitting form`).toBe(0);
  // The one allowed external reference: a precedent-order link into the open bucket named in the data file.
  const allowed = bundle.orders ? `${bundle.orders.base_url}/data/pdf/` : null;
  const external = [...container.querySelectorAll("[href],[src]")].filter((e) => {
    const target = e.getAttribute("href") ?? e.getAttribute("src") ?? "";
    if (!/^(https?:)?\/\//i.test(target)) return false;
    const orderLink = e.tagName === "A" && e.hasAttribute("data-order-link") && allowed !== null && target.startsWith(allowed)
      && e.getAttribute("rel") === "noopener noreferrer" && e.getAttribute("target") === "_blank";
    return !orderLink;
  });
  expect(external.length, `${where}: external reference`).toBe(0);
}

describe("the audit itself", () => {
  const holder = (html: string) => {
    const el = document.createElement("div");
    el.innerHTML = html;
    return el;
  };
  it("catches a free-text control, forbidden wording and an external link", () => {
    expect(() => audit(holder("<textarea></textarea>"), "t")).toThrow();
    expect(() => audit(holder('<input type="text">'), "t")).toThrow();
    expect(() => audit(holder("<p>Your case will be granted</p>"), "t")).toThrow();
    expect(() => audit(holder('<span aria-label="you should apply">x</span>'), "t")).toThrow();
    expect(() => audit(holder('<a href="https://example.com">x</a>'), "t")).toThrow();
    expect(() => audit(holder('<select><option>a</option></select><p>Of 9 comparable decided cases</p>'), "t")).not.toThrow();
  });
});

describe("route inventory", () => {
  it("lists every page App.tsx serves, so no page escapes the audits (axe reads the same list)", () => {
    const source = readFileSync(resolve(__dirname, "App.tsx"), "utf-8");
    const served = [...source.matchAll(/<Route\s+(index|path="([^"]+)")/g)]
      .map((m) => (m[1] === "index" ? "/" : `/${m[2]}`))
      .filter((p) => p !== "/*" && !p.includes(":"));
    expect([...PAGE_ROUTES].sort()).toEqual([...served].sort());
  });

  it("keeps each listed state on a listed route, so a state cannot name a page that does not exist", () => {
    for (const state of PAGE_STATES) expect(PAGE_ROUTES, state).toContain(state.split("?")[0]);
    expect(PAGE_STATES.length).toBeGreaterThan(0);
  });

  it("is the list scripts/axe_check.cjs reads", () => {
    const script = readFileSync(resolve(__dirname, "../../scripts/axe_check.cjs"), "utf-8");
    expect(script).toContain("routes.ts");
    expect(script).not.toMatch(/const PAGES = \[\s*"/);   // no hand-written list
  });
});

describe("every view", () => {
  it("has no free-text input, no forbidden wording and no external reference", async () => {
    const routes = [...PAGE_ROUTES, ...PAGE_STATES, "/nowhere"];
    for (const r of bundle.regions.tested) routes.push(`/regions/${r.slug}`);
    for (const g of bundle.groups.groups) routes.push(`/groups/${g.slug}`);
    for (const route of routes) {
      const c = await show(route);
      audit(c, route);
      cleanup();
    }
  }, 120_000);

  it("shows the label-audit gate before the external court results", async () => {
    const c = await show("/external");
    const text = c.textContent ?? "";
    expect(text.indexOf("Are the outcome labels reliable?")).toBeGreaterThan(-1);
    expect(text.indexOf("Are the outcome labels reliable?")).toBeLessThan(text.indexOf("Observed minus expected grant rate by court"));
  });
});

describe.skipIf(!has.lookup)("precedent lookup", () => {
  it("renders every filled cell with comparable-cases wording and an interval", async () => {
    const keys = Object.keys(bundle.lookup!.cells);
    expect(keys.length).toBeGreaterThan(50);
    const [first] = [keys[0]];
    const c0 = await show(`/lookup?category=${encodeURIComponent(first.split("|")[0])}`);
    expect(c0.textContent).toContain("comparable decided cases");
    cleanup();
    for (const key of keys) {
      const [category, court, band, section] = key.split("|");
      const q = new URLSearchParams({ category });
      if (court !== "*") q.set("court", court);
      if (band !== "*") q.set("band", band);
      if (section !== "*") q.set("section", section);
      const c = await show(`/lookup?${q}`);
      const text = c.textContent ?? "";
      expect(text, key).toMatch(/Of [\d,]+ comparable decided cases, [\d,]+ were granted bail\./);
      expect(text, key).toContain("95% interval");
      audit(c, `lookup ${key}`);
      cleanup();
    }
  }, 300_000);

  it("shows Insufficient data, and no figure, for a combination that is not in the data file", async () => {
    const cell = Object.entries(bundle.lookup!.cells).find(([k]) => k.split("|")[2] === "*" && k.split("|")[1] !== "*")!;
    const [category] = cell[0].split("|");
    const missing = ["under_6m", "6_12m", "over_12m", "not_recorded"].find(
      (b) => !(`${category}|${cell[0].split("|")[1]}|${b}|*` in bundle.lookup!.cells),
    )!;
    const c = await show(`/lookup?category=${encodeURIComponent(category)}&court=${encodeURIComponent(cell[0].split("|")[1])}&band=${missing}`);
    const text = c.textContent ?? "";
    expect(text).toContain("Insufficient data");
    expect(text).not.toMatch(/comparable decided cases, \d+ were granted/);
    expect(text).not.toContain("95% interval");
  });

  it("offers only fixed choices: selects, no typing", async () => {
    const c = await show("/lookup");
    expect(c.querySelectorAll("select").length).toBe(4);
    expect(screen.queryAllByRole("textbox").length).toBe(0);
  });
});

describe("cases like this", () => {
  const JARGON = ["adjusted", "standardised", "standardized", "interval", "confidence", "stratum", "cohort", "rule-recovered",
    "sensitivity", "jurisdiction", "precedent", "statistical", "probability", "model-validated", "dataset", "algorithm"];

  it("passes the privacy and wording audit for every court, group and bail type, and has no typing control", async () => {
    const s = bundle.similar!;
    expect(s).not.toBeNull();
    for (const court of s.courts) for (const category of s.categories) for (const bail of ["*", ...s.bail_types]) {
      const q = new URLSearchParams({ court: court.name, category });
      if (bail !== "*") q.set("bail", bail);
      const c = await show(`/similar?${q}`);
      const key = [court.name, category, bail].join("|");
      const cell = s.cells[key];
      const text = c.textContent ?? "";
      if (cell) {
        expect(text, key).toContain(`We counted ${cell.n.toLocaleString("en-US")} old cases that ended with a clear yes or no.`);
        expect(c.querySelectorAll("svg[role=img] circle").length, key).toBe(100);
      } else {
        expect(text, key).toContain("No number shown");
        expect(text, key).not.toMatch(/We counted [\d,]+ old cases that ended/);
        expect(c.querySelectorAll("svg[role=img] circle").length, key).toBe(0);
      }
      expect(c.querySelectorAll("select").length, key).toBe(3);
      audit(c, `similar ${key}`);
      cleanup();
    }
  }, 600_000);

  it("keeps jargon out of everything a young reader sees (the detail section and the choice lists are for adults)", async () => {
    const c = await show("/similar");
    const clone = c.cloneNode(true) as HTMLElement;
    clone.querySelectorAll("details, select, nav, aside, [data-adult]").forEach((e) => e.remove());
    const text = (clone.textContent ?? "").toLowerCase();
    for (const word of JARGON) expect(text, word).not.toContain(word);
    expect(text).toContain("is called bail");
    expect(text).toContain("it is not legal advice");
  });

  it("shows a number only where the data file holds the cell, with the same rounded share", async () => {
    const s = bundle.similar!;
    const [key, cell] = Object.entries(s.cells).find(([k, v]) => k.endsWith("|*") && v.n >= 100)!;
    const [court, category] = key.split("|");
    const c = await show(`/similar?court=${encodeURIComponent(court)}&category=${encodeURIComponent(category)}`);
    expect(c.textContent).toContain(`About ${outOf100(cell)} got a yes.`);
    const link = [...c.querySelectorAll("a")].find((a) => a.textContent === "See the list of orders");
    if (has.orders) expect(link!.getAttribute("href")).toContain(`/orders?court=${encodeURIComponent(court)}`);
    else expect(link, "a build without the orders file must not offer a link to it").toBeUndefined();
  });
});
