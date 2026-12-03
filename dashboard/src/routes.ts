/** Every top-level page of the dashboard. One list, read by the guardrail tests and by scripts/axe_check.cjs, so a
 *  page added to App.tsx cannot be left out of the checks (a test fails if the two disagree).
 *  Keep each path as a plain quoted string: the accessibility script reads this file as text. */
export const PAGE_ROUTES = [
  "/",
  "/reliability",
  "/regions",
  "/groups",
  "/lookup",
  "/external",
  "/larger",
  "/similar",
  "/orders",
  "/method",
  "/case-study",
  "/experiments",
];

/** States of a listed page that are reached by a query (a different view of the same route, not a new route). The guardrail tests and the
 *  accessibility and keyboard scripts visit these too, so a view behind a button is checked like a page. */
export const PAGE_STATES = [
  "/experiments?view=historical",
  "/experiments?view=lab",
];
