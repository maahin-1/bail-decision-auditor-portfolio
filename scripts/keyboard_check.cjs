// Keyboard-only and accessibility-tree check of the built dashboard, driven through real key presses in Edge or Chrome.
// What it is: scripted Tab / Shift+Tab / Enter / Space / arrow / Escape flows, plus a read of the browser's accessibility tree
// (roles, names, states, headings, landmarks). What it is NOT: a screen reader. It cannot say how NVDA, JAWS, Narrator or VoiceOver
// speak a page. The accessibility tree is the input those tools read, so it is a useful proxy, never a substitute.
//
//   python scripts/serve_dashboard.py &
//   PLAYWRIGHT_CORE=/some/dir/node_modules/playwright-core node scripts/keyboard_check.cjs [out.json]
//
// Every finding is printed as FINDING or NOTE; the full record goes to the JSON file. Exit code 1 if any FINDING is raised.
const fs = require("fs");
const path = require("path");

const root = path.resolve(__dirname, "..");
const { chromium } = require(process.env.PLAYWRIGHT_CORE || "playwright-core");
const browserPath = process.env.BROWSER_PATH || "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const base = process.env.DASHBOARD_URL || "http://127.0.0.1:8770";
const outFile = process.argv[2] || path.join(root, "keyboard_check_result.json");
const routesSource = fs.readFileSync(path.join(root, "dashboard", "src", "routes.ts"), "utf8");
const PAGES = [...routesSource.slice(routesSource.indexOf("PAGE_ROUTES")).matchAll(/"(\/[^"]*)"/g)].map((m) => m[1]);
if (PAGES.length < 10) { console.error("ERROR route inventory not read:", PAGES); process.exit(2); }

const record = { browser: null, started: new Date().toISOString(), pages: {}, flows: {}, findings: [], notes: [] };
const finding = (where, text) => { record.findings.push({ where, text }); console.log(`FINDING [${where}] ${text}`); };
const note = (where, text) => { record.notes.push({ where, text }); console.log(`NOTE    [${where}] ${text}`); };

const FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),select:not([disabled]),textarea:not([disabled]),summary,[tabindex]:not([tabindex="-1"])';

// Runs in the page: description of the focused element.
const describeActive = () => {
  const el = document.activeElement;
  if (!el || el === document.body) return { body: true };
  const label = el.getAttribute("aria-label");
  const labelledby = el.getAttribute("aria-labelledby");
  const byId = labelledby ? labelledby.split(/\s+/).map((i) => (document.getElementById(i) || {}).textContent || "").join(" ") : "";
  const assoc = el.labels && el.labels.length ? Array.from(el.labels).map((l) => l.textContent).join(" ") : "";
  const name = (label || byId || assoc || el.textContent || el.getAttribute("title") || "").replace(/\s+/g, " ").trim();
  const cs = getComputedStyle(el);
  const r = el.getBoundingClientRect();
  const outline = cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) > 0;
  const shadow = cs.boxShadow && cs.boxShadow !== "none";
  return {
    tag: el.tagName.toLowerCase(), role: el.getAttribute("role") || "", id: el.id || "", kb: el.dataset.kb === undefined ? null : +el.dataset.kb, name: name.slice(0, 90),
    expanded: el.getAttribute("aria-expanded"), sort: el.closest("th") ? el.closest("th").getAttribute("aria-sort") : null,
    indicator: outline || shadow, outline: `${cs.outlineStyle} ${cs.outlineWidth}`,
    visible: r.width > 0 && r.height > 0 && r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth,
    w: Math.round(r.width), h: Math.round(r.height),
  };
};

const expectedFocusables = (sel) => {
  const out = [];
  let n = 0;
  for (const el of document.querySelectorAll(sel)) {
    const r = el.getBoundingClientRect();
    if (el.closest("[hidden]") || el.closest("[inert]")) continue;
    const det = el.closest("details");
    if (det && !det.open && !el.matches("summary")) continue;
    if (det && !det.open && el.matches("summary") && el.parentElement !== det) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === "hidden" || cs.display === "none") continue;
    if (r.width === 0 && r.height === 0 && !el.classList.contains("skip-link")) continue;
    const label = el.getAttribute("aria-label") || (el.textContent || "").replace(/\s+/g, " ").trim();
    el.dataset.kb = String(n);
    out.push({ kb: n++, tag: el.tagName.toLowerCase(), name: label.slice(0, 90) });
  }
  return out;
};

async function open(ctx, route) {
  const page = await ctx.newPage();
  await page.goto(`${base}/#${route}`);
  await page.waitForSelector("main h1, main [role=alert]", { timeout: 15000 });
  await page.waitForTimeout(700);
  await page.evaluate(() => { if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur(); });
  return page;
}

async function tabWalk(page, cap = 260) {
  const steps = [];
  let stuck = 0;
  for (let i = 0; i < cap; i++) {
    await page.keyboard.press("Tab");
    const d = await page.evaluate(describeActive);
    if (d.body) { steps.push({ end: true }); break; }
    const prev = steps[steps.length - 1];
    const same = (a, b) => (a.kb !== null && b.kb !== null ? a.kb === b.kb : a.tag === b.tag && a.id === b.id && a.name === b.name && a.w === b.w);
    if (prev && prev.tag && same(prev, d)) { stuck++; if (stuck >= 3) { steps.push({ trap: true, ...d }); break; } } else stuck = 0;
    if (steps.length > 2 && same(steps[0], d)) { steps.push({ wrapped: true }); break; }
    steps.push(d);
  }
  return steps;
}

(async () => {
  const browser = await chromium.launch({ executablePath: browserPath, headless: true });
  record.browser = `${browser.version()} (Edge, headless, driven by playwright-core)`;
  console.log("browser", record.browser);

  // 1. Tab order, focus indicator, unnamed controls and the accessibility tree, for every page at desktop and phone width.
  for (const [w, h] of [[1440, 900], [375, 800]]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, reducedMotion: "reduce" });
    for (const route of PAGES) {
      const key = `${route}@${w}`;
      const page = await open(ctx, route);
      const expected = await page.evaluate(expectedFocusables, FOCUSABLE);
      const steps = await tabWalk(page);
      const reached = new Set(steps.filter((s) => s.tag && s.kb !== null).map((s) => s.kb));
      const unreached = expected.filter((e) => !reached.has(e.kb));
      const noIndicator = steps.filter((s) => s.tag && !s.indicator).map((s) => `${s.tag}:${s.name}`);
      const unnamed = steps.filter((s) => s.tag && !s.name && s.tag !== "main").map((s) => `${s.tag}#${s.id}`);
      const offscreen = steps.filter((s) => s.tag && !s.visible).map((s) => `${s.tag}:${s.name}`);
      const trap = steps.find((s) => s.trap);
      const tree = await page.locator("body").ariaSnapshot();
      const meta = await page.evaluate(() => ({
        lang: document.documentElement.lang, title: document.title,
        h1: Array.from(document.querySelectorAll("h1")).map((e) => e.textContent.trim()),
        levels: Array.from(document.querySelectorAll("h1,h2,h3,h4,h5,h6")).map((e) => +e.tagName[1]),
        landmarks: ["banner", "navigation", "main", "complementary", "contentinfo"].map((r) => [r, document.querySelectorAll(`[role=${r}],${{ banner: "header", navigation: "nav", main: "main", complementary: "aside", contentinfo: "footer" }[r]}`).length]),
        liveRegions: document.querySelectorAll("[aria-live],[role=status],[role=alert]").length,
      }));
      const skips = meta.levels.filter((l, i) => i > 0 && l - meta.levels[i - 1] > 1).length;
      record.pages[key] = { tabStops: steps.filter((s) => s.tag).length, unreached, noIndicator, unnamed, offscreen, trap: !!trap, headingSkips: skips, ...meta, tree };
      console.log(`${key.padEnd(18)} stops=${String(record.pages[key].tabStops).padStart(3)} unreached=${unreached.length} noIndicator=${noIndicator.length} unnamed=${unnamed.length} h1=${meta.h1.length} skips=${skips} live=${meta.liveRegions} title="${meta.title}"`);
      if (trap) finding(key, `keyboard trap at ${trap.tag} "${trap.name}"`);
      if (unreached.length) finding(key, `visible controls never reached by Tab: ${unreached.map((u) => `${u.tag}:${u.name}`).join("; ").slice(0, 300)}`);
      if (noIndicator.length) finding(key, `no focus outline or shadow on: ${[...new Set(noIndicator)].join("; ").slice(0, 300)}`);
      if (unnamed.length) finding(key, `focusable element with no accessible name: ${unnamed.join("; ")}`);
      if (meta.h1.length !== 1) finding(key, `expected one h1, found ${meta.h1.length}`);
      if (skips) finding(key, `heading level skipped ${skips} time(s): ${meta.levels.join(",")}`);
      if (!meta.lang) finding(key, "html has no lang attribute");
      await page.close();
    }
    await ctx.close();
  }

  // 2. Flows, desktop.
  {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });

    // 2a. skip link
    let page = await open(ctx, "/");
    await page.keyboard.press("Tab");
    const first = await page.evaluate(describeActive);
    const skipRect = await page.evaluate(() => { const r = document.activeElement.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height }; });
    await page.keyboard.press("Enter");
    const afterSkip = await page.evaluate(describeActive);
    await page.keyboard.press("Tab");
    const afterTab = await page.evaluate(describeActive);
    record.flows.skipLink = { first, skipRect, afterSkip, afterTab };
    console.log("skipLink first=", first.name, "| after Enter focus=", afterSkip.tag + "#" + afterSkip.id, "| next Tab=", afterTab.tag, afterTab.name);
    if (!/skip/i.test(first.name)) finding("skip link", `first Tab stop is "${first.name}", not the skip link`);
    if (!first.visible || skipRect.w < 10) finding("skip link", "skip link is not visible when focused");
    if (afterSkip.id !== "content") finding("skip link", `Enter on the skip link left focus on ${afterSkip.tag}#${afterSkip.id}, not main`);
    if (afterTab.tag && /Overview|Reliability|Regions|Groups|Precedent|External|Method|Larger|Cases like/.test(afterTab.name) && afterTab.tag === "a" && afterTab.role === "") {
      // a nav link right after the skip would mean focus did not really move
      const inMain = await page.evaluate(() => document.getElementById("content").contains(document.activeElement));
      if (!inMain) finding("skip link", `after the skip link, the next Tab went to "${afterTab.name}", outside main`);
    }
    await page.close();

    // 2b. route change by keyboard: where does focus go, does the page announce anything
    page = await open(ctx, "/");
    await page.evaluate(() => { for (const a of document.querySelectorAll("nav a")) if (a.textContent.trim() === "Reliability") a.focus(); });
    const before = await page.evaluate(describeActive);
    await page.keyboard.press("Enter");
    await page.waitForSelector("main h1");
    await page.waitForTimeout(600);
    const afterRoute = await page.evaluate(() => ({ hash: location.hash, title: document.title, h1: document.querySelector("main h1")?.textContent, active: (() => { const e = document.activeElement; return e ? `${e.tagName.toLowerCase()}#${e.id} "${(e.textContent || "").trim().slice(0, 40)}"` : "none"; })() }));
    record.flows.routeChange = { before: before.name, ...afterRoute };
    console.log("routeChange", JSON.stringify(record.flows.routeChange));
    if (afterRoute.hash !== "#/reliability") finding("route change", `Enter on the Reliability link gave ${afterRoute.hash}`);
    note("route change", `After activating a nav link with Enter, focus is on: ${afterRoute.active}; document.title is "${afterRoute.title}". A screen-reader user relies on the title and on where focus is to learn the page changed; whether it is announced needs a real screen reader.`);
    if (!/^h1#/.test(afterRoute.active)) finding("route change", `after a route change focus is on ${afterRoute.active}, not the new page's main heading`);
    if (afterRoute.title === "Bail Consistency Auditor" || !/Reliability/.test(afterRoute.title)) finding("route change", `document.title after the change is "${afterRoute.title}"`);
    await page.close();

    // 2c. Lookup: select by keyboard, result in the live region, coverage-map buttons
    page = await open(ctx, "/lookup");
    const live = () => page.evaluate(() => (document.querySelector('[aria-label="Lookup result"]')?.textContent || "").replace(/\s+/g, " ").trim().slice(0, 140));
    if (!(await page.evaluate(() => !!document.querySelector("main select")))) {
      // A build that leaves the lookup out (the public snapshot) serves a page that says so. The flow is NOT RUN, and that is recorded, not passed.
      const said = await page.evaluate(() => /not part of this build/i.test(document.querySelector("main")?.textContent || ""));
      note("lookup", `flow NOT RUN: this build has no lookup controls (page says it is omitted: ${said}). A page that neither offers the lookup nor says it is omitted would be a finding.`);
      if (!said) finding("lookup", "no lookup controls and the page does not say that the lookup is omitted");
      record.flows.lookupSelect = { skipped: "omitted in this build", pageSaysOmitted: said };
      await page.close();
    } else {
    const liveBefore = await live();
    await page.evaluate(() => document.querySelector("main select").focus());
    const sel = await page.evaluate(describeActive);
    await page.keyboard.press("ArrowDown");
    await page.waitForTimeout(400);
    const liveAfter = await live();
    const selValue = await page.evaluate(() => document.querySelector("main select").selectedOptions[0].textContent);
    record.flows.lookupSelect = { select: sel.name, selected: selValue, liveBefore, liveAfter };
    console.log("lookup select=", sel.name, "->", selValue, "| live changed:", liveBefore !== liveAfter);
    if (!sel.name) finding("lookup", "first select has no accessible name");
    if (liveBefore === liveAfter) note("lookup", "ArrowDown on the first select did not change the live-region text (the first option may repeat, or the result needs more than one choice).");
    const cell = page.locator('main button[aria-label$="Open this lookup."]').first();
    if (await cell.count()) {
      await cell.focus();
      const cellName = await page.evaluate(describeActive);
      const liveBeforeCell = await live();
      await page.keyboard.press("Enter");
      await page.waitForTimeout(500);
      const liveAfterCell = await live();
      record.flows.coverageCell = { name: cellName.name, liveBeforeCell, liveAfterCell };
      console.log("coverage cell", cellName.name, "| activation changes result:", liveBeforeCell !== liveAfterCell);
      if (!cellName.indicator) finding("lookup coverage map", "focused cell has no visible focus indicator");
    } else note("lookup", "no coverage-map button found to test");
    const region = await page.evaluate(() => { const r = document.querySelector('[role=region][aria-label="Coverage map"]'); return r ? { tabindex: r.getAttribute("tabindex"), scrolls: r.scrollWidth > r.clientWidth } : null; });
    record.flows.coverageRegion = region;
    await page.close();
    }

    // 2d. Orders: sortable column headers, pagination
    page = await open(ctx, "/orders");
    if (await page.evaluate(() => /not part of this build/i.test(document.querySelector("main")?.textContent || ""))) {
      note("orders", "flow NOT RUN: the page says the orders are not part of this build (public snapshot).");
      record.flows.sort = { skipped: "omitted in this build" };
    }
    const sortBtn = page.locator("main th button").first();
    if (await sortBtn.count()) {
      await sortBtn.focus();
      const th = () => page.evaluate(() => document.activeElement.closest("th")?.getAttribute("aria-sort"));
      const s0 = await th();
      await page.keyboard.press("Enter");
      const s1 = await th();
      await page.keyboard.press("Space");
      const s2 = await th();
      record.flows.sort = { s0, afterEnter: s1, afterSpace: s2 };
      console.log("sort aria-sort", s0, "->", s1, "->", s2);
      if (s0 === s1 || s1 === s2) finding("orders sort", `aria-sort did not change on keys: ${s0} -> ${s1} -> ${s2}`);
    } else note("orders", "no sortable header found");
    const next = page.getByRole("button", { name: /next/i }).first();
    if (await next.count()) {
      await next.focus();
      const pageText = () => page.evaluate(() => (document.querySelector('[aria-label="Orders result"]')?.textContent || "").replace(/\s+/g, " ").slice(0, 100));
      const t0 = await pageText();
      await page.keyboard.press("Enter");
      await page.waitForTimeout(300);
      const t1 = await pageText();
      const prevDisabled = await page.getByRole("button", { name: /prev/i }).first().isEnabled().catch(() => null);
      record.flows.pagination = { changed: t0 !== t1, previousEnabledAfterNext: prevDisabled };
      console.log("pagination changed:", t0 !== t1, "previous enabled after next:", prevDisabled);
      const focusKept = await page.evaluate(() => document.activeElement?.tagName.toLowerCase());
      note("orders pagination", `after activating Next, focus is on <${focusKept}> and the page contents changed: ${t0 !== t1}. Whether a screen reader is told the page changed needs a real screen reader.`);
    } else note("orders", "no pagination control found (few rows?)");
    await page.close();

    // 2e. Similar: details/summary by Enter and Space
    page = await open(ctx, "/similar");
    const sum = page.locator("main details > summary").first();
    if (await sum.count()) {
      await sum.focus();
      const open0 = await page.evaluate(() => document.querySelector("main details").open);
      await page.keyboard.press("Enter");
      const open1 = await page.evaluate(() => document.querySelector("main details").open);
      await page.keyboard.press("Space");
      const open2 = await page.evaluate(() => document.querySelector("main details").open);
      record.flows.details = { start: open0, afterEnter: open1, afterSpace: open2 };
      console.log("details open", open0, "->", open1, "->", open2);
      if (open0 === open1 || open1 === open2) finding("similar details", `summary did not toggle on Enter/Space: ${open0} -> ${open1} -> ${open2}`);
    }
    const sims = await page.evaluate(() => Array.from(document.querySelectorAll("main select")).map((s) => ({ id: s.id, name: (s.labels && s.labels[0] ? s.labels[0].textContent : s.getAttribute("aria-label") || "").trim(), described: !!s.getAttribute("aria-describedby") })));
    record.flows.similarSelects = sims;
    for (const s of sims) if (!s.name) finding("similar", `select #${s.id} has no label`);
    await page.close();

    // 2f. Show data / Hide data disclosure
    page = await open(ctx, "/");
    const showBtn = page.getByRole("button", { name: /show data/i }).first();
    if (await showBtn.count()) {
      await showBtn.focus();
      const e0 = await page.evaluate(() => document.activeElement.getAttribute("aria-expanded"));
      await page.keyboard.press("Enter");
      const e1 = await page.evaluate(() => document.activeElement.getAttribute("aria-expanded"));
      const label1 = await page.evaluate(() => document.activeElement.textContent.trim());
      await page.keyboard.press("Space");
      const e2 = await page.evaluate(() => document.activeElement.getAttribute("aria-expanded"));
      record.flows.showData = { e0, e1, label1, e2 };
      console.log("show data aria-expanded", e0, "->", e1, `(${label1})`, "->", e2);
      if (e0 === e1 || e1 === e2) finding("show data", `aria-expanded did not toggle on Enter/Space: ${e0} -> ${e1} -> ${e2}`);
    } else note("overview", "no Show data button on the overview");
    await page.close();
    await ctx.close();
  }

  // 3. Phone width: menu button, open, move, Escape, activate a link.
  {
    const ctx = await browser.newContext({ viewport: { width: 375, height: 800 }, reducedMotion: "reduce" });
    const page = await open(ctx, "/");
    await page.keyboard.press("Tab");
    const t1 = await page.evaluate(describeActive);
    await page.keyboard.press("Tab");
    const t2 = await page.evaluate(describeActive);
    record.flows.mobileFirstStops = [t1.name, t2.name];
    await page.locator('button[aria-label="Open menu"]').focus();
    await page.keyboard.press("Enter");
    await page.waitForTimeout(300);
    const opened = await page.evaluate(() => ({ expanded: document.querySelector("header button")?.getAttribute("aria-expanded"), menu: !!document.getElementById("mobile-nav"), label: document.querySelector("header button")?.getAttribute("aria-label") }));
    await page.keyboard.press("Tab");
    const inMenu = await page.evaluate(describeActive);
    await page.keyboard.press("Escape");
    await page.waitForTimeout(300);
    const afterEsc = await page.evaluate(() => ({ menu: !!document.getElementById("mobile-nav"), active: (() => { const e = document.activeElement; return `${e.tagName.toLowerCase()} "${(e.getAttribute("aria-label") || e.textContent || "").trim().slice(0, 40)}"`; })() }));
    record.flows.mobileMenu = { opened, firstTabAfterOpen: inMenu.name, afterEscape: afterEsc };
    console.log("mobile menu", JSON.stringify(record.flows.mobileMenu));
    if (opened.expanded !== "true" || !opened.menu) finding("mobile menu", "Enter on the menu button did not open the menu / set aria-expanded");
    if (opened.label !== "Close menu") finding("mobile menu", `button label after opening is "${opened.label}"`);
    if (afterEsc.menu) finding("mobile menu", `Escape does not close the open menu (focus is on ${afterEsc.active}); keyboard users must Shift+Tab back to the button to close it`);
    // activate a link through the menu
    if (!afterEsc.menu) await page.locator('button[aria-label="Open menu"]').click();
    await page.evaluate(() => { for (const a of document.querySelectorAll("#mobile-nav a")) if (a.textContent.trim() === "Regions") a.focus(); });
    await page.keyboard.press("Enter");
    await page.waitForTimeout(600);
    const afterLink = await page.evaluate(() => ({ hash: location.hash, menu: !!document.getElementById("mobile-nav"), active: (() => { const e = document.activeElement; return `${e.tagName.toLowerCase()}#${e.id} "${(e.getAttribute("aria-label") || e.textContent || "").trim().slice(0, 40)}"`; })() }));
    record.flows.mobileLink = afterLink;
    console.log("mobile link", JSON.stringify(afterLink));
    if (afterLink.hash !== "#/regions") finding("mobile menu", `Enter on the Regions link gave ${afterLink.hash}`);
    if (afterLink.menu) finding("mobile menu", "the menu stayed open after a link was activated");
    if (/^body/.test(afterLink.active) || /^div#"/.test(afterLink.active)) finding("mobile menu", `after a menu link is activated the focused element is removed; focus falls to ${afterLink.active} (focus lost to the document)`);
    await ctx.close();
  }

  // 5. Page titles: one per route, distinct, naming the page (WCAG 2.4.2). A single-page app that never changes document.title
  //    gives a screen-reader user no cue that the page changed.
  {
    const titles = {};
    for (const key of Object.keys(record.pages)) if (key.endsWith("@1440")) titles[key.split("@")[0]] = record.pages[key].title;
    record.flows.titles = titles;
    const counts = {};
    for (const t of Object.values(titles)) counts[t] = (counts[t] || 0) + 1;
    const dup = Object.entries(counts).filter(([, c]) => c > 1);
    for (const [t, c] of dup) finding("page titles", `${c} of ${PAGES.length} routes share the title "${t}": ${Object.keys(titles).filter((r) => titles[r] === t).join(", ")}`);
  }

  // 6. Self-test: the checks above must be able to fail. Inject a nameless button with no focus indicator and a trap-free page, and
  //    require the walk to report both. If it does not, a clean result above means nothing.
  {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
    const page = await open(ctx, "/method");
    await page.evaluate(() => {
      const b = document.createElement("button");
      b.id = "selftest-bad"; b.type = "button";
      b.setAttribute("style", "outline:none;box-shadow:none;width:20px;height:20px");
      document.querySelector("main").appendChild(b);
    });
    const expected = await page.evaluate(expectedFocusables, FOCUSABLE);
    const steps = await tabWalk(page);
    const bad = steps.find((x) => x.id === "selftest-bad");
    const ok = !!bad && !bad.name && !bad.indicator && expected.some((e) => e.kb === bad.kb);
    record.flows.selfTest = { injectedFound: !!bad, unnamedDetected: !!bad && !bad.name, noIndicatorDetected: !!bad && !bad.indicator };
    console.log("self-test (injected nameless, indicator-less button detected):", ok);
    if (!ok) finding("self-test", "the harness did not detect an injected nameless, indicator-less button; its clean results are not trustworthy");
    await ctx.close();
  }

  // Reflow at 320 px is covered by axe_check.cjs, not here.
  await browser.close();
  record.finished = new Date().toISOString();
  fs.writeFileSync(outFile, JSON.stringify(record, null, 2));
  console.log(`\n${record.findings.length} finding(s), ${record.notes.length} note(s). Record: ${outFile}`);
  process.exit(record.findings.length ? 1 : 0);
})().catch((e) => { console.error("SCRIPT ERROR", e); process.exit(2); });
