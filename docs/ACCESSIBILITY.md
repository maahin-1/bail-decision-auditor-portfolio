# Accessibility checks: what was done, with what, and what is still open

Each layer below is recorded separately. A result from one layer says nothing about the others.

| Layer | Status | Date |
|---|---|---|
| A. axe-core automated check (`scripts/axe_check.cjs`) | done, 0 violations | before 2026-11-14 |
| B. First-Tab check (inside `axe_check.cjs`) | done, limited to the first stop | before 2026-11-14 |
| C1. Scripted full-keyboard walk and accessibility-tree read (`scripts/keyboard_check.cjs`), build before the fixes | done, 3 findings | 2026-11-14 |
| C2. The same script, axe and dashboard tests on the build with the fixes | done, 0 findings | 2026-11-14 |
| D. Real screen reader (speech output) | **not done** | pending |
| E. Forced-colours / high-contrast mode in a real OS setting | **not done** | pending |

## A and B (earlier, unchanged)

axe-core on every page in `dashboard/src/routes.ts` at 1440, 375 and 320 px, details shut and open, reduced motion: 0 violations. The first Tab
lands on a visible element. Automated rules catch a minority of accessibility problems; this layer does not show the page is usable by keyboard
or screen reader.

## C1. Scripted full-keyboard walk and accessibility-tree read, build before the fixes

This section is kept as evidence for the build that existed when it was run. It is not edited to match later builds; C2 records those. The
application build (the JavaScript bundle name) was not recorded for this run; the data release was the one below.

**What it is.** Real key presses (Tab, Enter, Space, arrows, Escape) sent to the built page, plus a read of the browser's accessibility tree
(roles, names, states, headings). **What it is not.** A screen reader. It cannot say what NVDA, JAWS, Narrator or VoiceOver speak. The
accessibility tree is the input those tools read, so it is a proxy for what they could announce, never a substitute for hearing it.

- **Browser:** Microsoft Edge 157.0.4341.46, headless, Windows 11, driven by playwright-core 1.65.0. No other browser was tried.
- **Assistive technology:** none (see D).
- **Build tested:** release `477c29aaf84679a7` (content `6376cad0c133`), served locally by `scripts/serve_dashboard.py` on 127.0.0.1:8770, reduced motion.
- **Script:** `scripts/keyboard_check.cjs` (usage in its header). Full record, including each page's accessibility tree, kept in the ignored
  `artifacts/accessibility/keyboard_check_2026-11-14.json`.
- **Self-test:** the script injects a nameless button with no focus indicator on `/method` and must detect it. It did. A first run of the script
  produced false "keyboard trap" and "unreached control" reports (it matched controls by name, and repeated link names collided); it now
  identifies controls by DOM index, and the first-run results are discarded, not counted.

**Flows tested.**

1. Every page in the route inventory (10) at 1440 and 375 px: Tab from the document start through to the end. For each stop: focus indicator
   present (outline or shadow), accessible name present, element within the viewport. Also: every visible focusable element reached, no trap, one `h1`,
   no skipped heading level, `lang` set. Results: all 20 page walks clean on these measures (7 to 102 stops per page).
2. Skip link: first Tab stop is "Skip to content", visible when focused; Enter moves focus to `main`; the next Tab lands inside `main`.
3. Route change by keyboard (Enter on a nav link).
4. Lookup: a select changed with ArrowDown updates the live region; a coverage-map button activated with Enter changes the result.
5. Orders: Next button by Enter changes the list; Previous becomes enabled. (No sortable headers exist on that page.)
6. Similar: `details`/`summary` toggles on Enter and on Space; its three selects have labels.
7. "Show data" / "Hide data" disclosure: `aria-expanded` toggles on Enter and on Space.
8. Phone width (375 px): menu button opens with Enter (`aria-expanded` true, label "Close menu"); a menu link is activated with Enter.

**What the accessibility tree shows (from the record).** A `navigation "Main"`, one `main`, one level-1 heading per page, regions and tables
named, every form control a named `combobox` or `button`, and no unnamed button, link or image.

**Findings (all three are real, reproducible, and not fixed yet).**

1. **Page titles are not distinct.** 9 of 10 routes share the document title "Bail Consistency Auditor" (`/similar` alone sets its own). A
   single-page app that never updates the title gives a screen-reader user no cue that the page changed (WCAG 2.4.2).
2. **Focus is lost when a menu link is activated at phone width.** The menu closes, the focused link is removed, and focus falls to the document
   (`body`). A keyboard or screen-reader user restarts from the top of the page after every navigation (WCAG 2.4.3).
3. **Escape does not close the open phone menu.** Focus is inside the menu; the user must Shift+Tab back to the button to close it. Not a WCAG
   failure on its own, but a common expectation for a disclosure menu.

**Notes (not findings).**

- After a nav link is activated on desktop, focus stays on the link and the content changes; there is no announcement and the title is unchanged
  (finding 1). Whether this is acceptable needs a screen reader.
- The orders list has repeated link names ("Open order, decided Dec 2025, Uttarakhand (public PDF, opens in a new tab)"); the row gives context
  but a screen-reader user listing links cannot tell them apart.
- After Next on the orders list, focus stays on the button and the list changes; nothing marks the change as a live update.
- The script's landmark counter is crude (it counts a hidden mobile header) and is not used here.

## C2. After the fixes (a different build, recorded separately)

The three findings above were fixed in the commit "fix: identify routes and preserve keyboard focus during navigation":

1. **Titles.** Every page in the route inventory has its own title, "<page> - Bail Consistency Auditor" (`dashboard/src/lib/routeTitles.ts`; a
   page outside the inventory, such as a region or group page, uses its own heading). A test checks the titles against the route inventory and
   that no two are equal. A title identifies the page; it does not by itself make assistive technology announce the navigation.
2. **Focus after navigation.** One effect in `Shell` runs on every route change, on browser Back and Forward, and on activating a navigation link
   (including a link to the page already open). It sets the title and moves focus to the destination's main heading (the main region if there is
   none). The first paint never takes focus. The phone menu closes on a link, so its focused link no longer disappears.
3. **Escape.** Escape closes the open phone menu and returns focus to the button that opened it; with the menu shut it does nothing.

Filters, pagination, details and "Show data" do not change the route, so they never reach that effect and keep their own focus. Tests cover a
filter change, paging, expanding a details element and changing the picked case on the similar-cases page.

- **Application build tested:** JavaScript bundle `index-CM6Vg65e.js`, stylesheet `index-C-3bbw37.css` (content-hashed names from the production build).
- **Data release (unchanged):** release `477c29aaf84679a7`, content `6376cad0c133`, data build id `7084bd31fe6d8bd2`. The fixes touch only the application;
  no analysis was rerun.
- **Browser and tool:** the same as C1 (Edge 157.0.4341.46, headless, playwright-core 1.65.0); no assistive technology.
- **Scripted keyboard check:** 0 findings. The title, route-change focus (now on the `h1`), Escape and phone-menu-link checks pass. The script now
  fails if focus after a route change is not on the heading or the title is the old shared one. Tab-stop counts per page are the same as in C1
  (no stop was added or removed). The self-test still detects the injected bad button. Record: the ignored
  `artifacts/accessibility/keyboard_check_2026-11-14_after_fixes.json`.
- **axe-core:** 0 violations on every page at 1440, 375 and 320 px, details shut and open.
- **Dashboard tests:** 88 passed (75 before, 13 new in `src/components/navigation.test.tsx`); `tsc` and the production build pass. Run against
  the old `Shell`, five of the 13 new tests fail (title, focus on route change, focus on a same-page link, Escape, focus after a menu link), so they
  detect the findings; the other eight guard focus that must not change.
- **Still open for the real screen-reader sessions (D):** whether the title and heading focus are announced as a page change; the repeated order-link
  names; and whether pagination changes need a live announcement. These were left as review items on purpose.

## D. Real screen reader: not done, and why

This environment has no NVDA or JAWS, and Narrator's speech cannot be heard or captured here. Nothing in C counts as a screen-reader pass. A
person who uses one should run, at minimum, NVDA + Edge (or Firefox) and VoiceOver + Safari, through these flows and record the product, version,
browser, what was announced and any confusion:

1. Open the page; learn which page this is (title, first heading) and use the skip link.
2. Move between pages with the nav; say how the change was noticed.
3. Overview and Reliability: read a chart's summary and open "Show data".
4. Lookup and Cases like this: change each select; hear the result; for Lookup, use the coverage map.
5. Orders: filter, move to the next page, open an order link.
6. Phone width or 200% zoom: open the menu, choose a page, close it.
7. Read the statements about what the page cannot show; confirm they are announced in reading order and are not skipped by heading navigation.

## E. Forced colours

Forced-colours styles exist in the stylesheet. They have not been viewed in a real Windows high-contrast theme.

## F. Phase 3 pages: technical case study and ML experiments

Two routes were added (`/case-study`, `/experiments`) and the route inventory (`dashboard/src/routes.ts`) now lists 12 pages plus two states reached by a query
(`PAGE_STATES`: `/experiments?view=historical`, `/experiments?view=lab`), which the guardrail tests and both scripts visit. The experiments views are `aria-pressed`
buttons, not ARIA tabs; choosing one updates the URL and the document title and leaves focus on the button.

Run on the rebuilt app (Edge, headless): `scripts/axe_check.cjs` over all 14 entries at 1440, 375 and 320 px with details shut and open: 0 violations, no horizontal scroll, first Tab visible.
`scripts/keyboard_check.cjs` over the same list at 1440 and 375 px: 0 findings (the three notes are the earlier ones). Two real defects were found and fixed along the way: inline links in the walkthrough relied on colour alone, and long
chips and confusion tables forced horizontal scroll at 375 and 320 px; the view titles were also identical until the open view was added to the title. These are automated checks and a read of the
accessibility tree. They are not a screen-reader session, a forced-colours view or usability testing with disabled people; those remain open.

After an independent review three more markup changes were made: the commands block on the case study is a named, focusable scrolling region (a name on a bare `pre`
is not reliably exposed); the pipeline list keeps list semantics (`role="list"`, which Safari and VoiceOver drop from a list styled without markers); and switching
experiment views is announced through a polite live region while focus stays on the button. The fold chart's axis now widens rather than drawing a score off the chart.
Re-run on that build (application revision `ec5cc5e`, data build `2e4425db6b2416ee`): axe over all 14 entries at 1440, 375 and 320 px, details shut and open, 0 violations
and no horizontal scroll; keyboard check 0 findings, the same three notes (record: the ignored `artifacts/accessibility/keyboard_check_2026-11-26_review_fixes.json`).
Whether the live announcement is spoken has not been heard with a screen reader.

## G. The public snapshot demo (a build without the lookup and the orders)

Run on a clean copy of the public candidate (fresh virtual environment, `npm ci`, the committed snapshot installed, the built app served from it), Edge headless:

- **axe-core** (`scripts/axe_check.cjs`): all 14 listed pages and states at 1440, 375 and 320 px, details shut and open: 0 violations, no horizontal scroll.
- **Scripted keyboard walk** (`scripts/keyboard_check.cjs`): 0 findings. The two flows that need the lookup and the orders list are **not run** in this build: the script records them as notes ("flow NOT RUN"), and
  raises a finding if a page neither offers the feature nor says it is omitted. The other flows (skip link, route change, details, "Show data", phone menu, Escape) pass as before.
- **Browser check** of the pages at the three widths: each page renders its heading and the public-snapshot banner without overflow; the lookup and orders pages say they are not part of this build and show no controls; the navigation
  does not list them; the experiment views switch and survive a reload; no console error and no request leaves the local server.

These are automated checks and a read of the page, not a screen-reader session, not a forced-colours view and not usability testing with disabled people. Those remain open.
