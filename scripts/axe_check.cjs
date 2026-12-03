// Accessibility check of the built dashboard: axe-core on every page (the route inventory, dashboard/src/routes.ts) at 1440,
// 375 and 320 px, with details shut and open, reduced motion and a settle delay (without them, headings that are still
// fading in report false colour-contrast violations). It also checks that the first Tab lands on a visible element.
// This is an automated check. It does not replace a real forced-colours or screen-reader pass.
//
//   python scripts/serve_dashboard.py &                       # http://127.0.0.1:8770/
//   npm install --prefix /some/dir playwright-core            # driver only; no browser download, it uses an installed Edge or Chrome
//   PLAYWRIGHT_CORE=/some/dir/node_modules/playwright-core BROWSER_PATH="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" \
//     node scripts/axe_check.cjs
//
// Exit code 1 if any violation or horizontal scroll is found.
const fs = require("fs");
const path = require("path");

const root = path.resolve(__dirname, "..");
const { chromium } = require(process.env.PLAYWRIGHT_CORE || "playwright-core");
const browserPath = process.env.BROWSER_PATH || "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const base = process.env.DASHBOARD_URL || "http://127.0.0.1:8770";
const AXE = fs.readFileSync(path.join(root, "dashboard", "node_modules", "axe-core", "axe.min.js"), "utf8");
// The page list is the dashboard's own route inventory (dashboard/src/routes.ts), so a new page is checked automatically.
const routesSource = fs.readFileSync(path.join(root, "dashboard", "src", "routes.ts"), "utf8");
const PAGES = [...routesSource.slice(routesSource.indexOf("PAGE_ROUTES")).matchAll(/"(\/[^"]*)"/g)].map((m) => m[1]);
if (PAGES.length < 10 || !PAGES.includes("/similar")) { console.error("ERROR route inventory not read:", PAGES); process.exit(2); }
const SIZES = [[1440, 900], [375, 800], [320, 800]];

(async () => {
  const browser = await chromium.launch({ executablePath: browserPath, headless: true });
  let problems = 0;
  for (const [w, h] of SIZES) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, reducedMotion: "reduce" });
    const page = await ctx.newPage();
    for (const route of PAGES) {
      await page.goto(`${base}/#${route}`, { waitUntil: "networkidle" });
      await page.waitForSelector("main", { timeout: 15000 });
      await page.waitForTimeout(1800);
      await page.evaluate(AXE);
      // Once with every <details> closed (what a visitor first sees), once with them open (the tables behind them).
      for (const open of [false, true]) {
        await page.evaluate((o) => document.querySelectorAll("details").forEach((d) => (d.open = o)), open);
        const found = await page.evaluate(async () => {
          const r = await window.axe.run(document, { resultTypes: ["violations"] });
          return r.violations.map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.length }));
        });
        const scrolls = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1);
        // Keyboard: the first Tab from the top of the page must land on a visible, focusable element inside the document.
        // A click at the top-left corner puts the keyboard starting point there, so the check does not depend on where the
        // previous pass left focus.
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.mouse.click(1, 1);
        await page.keyboard.press("Tab");
        const focused = await page.evaluate(() => {
          const el = document.activeElement;
          if (!el || el === document.body) return false;
          const box = el.getBoundingClientRect();
          return box.width > 0 && box.height > 0;
        });
        problems += found.length + (scrolls ? 1 : 0) + (focused ? 0 : 1);
        console.log(`${w}px ${route.padEnd(12)} ${open ? "details open  " : "details shut  "} violations: ${found.length}${scrolls ? "  HORIZONTAL SCROLL" : ""}${focused ? "" : "  NO FOCUS ON TAB"}`, found.length ? JSON.stringify(found) : "");
      }
    }
    await ctx.close();
  }
  await browser.close();
  console.log("problems:", problems);
  process.exit(problems ? 1 : 0);
})().catch((e) => { console.error("ERROR", e.message); process.exit(2); });
