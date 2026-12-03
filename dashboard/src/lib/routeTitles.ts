/** One document title per page. A single-page app never reloads, so without this every page keeps the first title and a person using
 *  assistive technology gets no cue that the page changed. Changing the title identifies the page; it does not by itself make
 *  assistive technology announce the navigation (focus handling in Shell does the rest, and a real screen reader still needs to confirm it).
 *  Keep the keys as plain quoted strings: a test checks them against PAGE_ROUTES in routes.ts. */
export const APP_TITLE = "Bail Consistency Auditor";

export const ROUTE_TITLES: Record<string, string> = {
  "/": "Overview",
  "/reliability": "Reliability",
  "/regions": "Regions",
  "/groups": "Groups",
  "/lookup": "Precedent lookup",
  "/external": "External check",
  "/larger": "Larger data set",
  "/similar": "Cases like this",
  "/orders": "Precedent orders",
  "/method": "Method and limits",
  "/case-study": "Technical case study",
  "/experiments": "ML experiments",
};

const strip = (pathname: string) => (pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname) || "/";

/** A page whose views sit behind buttons names the open view in its title, so each view is identifiable (and addressable). */
export const VIEW_TITLES: Record<string, Record<string, string>> = {
  "/experiments": { historical: "Historical experiments", lab: "Leakage and robustness lab" },
};

/** The title for a path. A path outside the page list (a region or group page, the not-found page) takes the page's own heading.
 *  `search` is the query string (`?view=lab`); a recognised view adds its name to the page title. */
export function routeTitle(pathname: string, heading?: string | null, search = ""): string {
  const path = strip(pathname);
  let page = ROUTE_TITLES[path] ?? (heading && heading.trim() ? heading.trim() : null);
  const view = VIEW_TITLES[path]?.[new URLSearchParams(search).get("view") ?? ""];
  if (page && view) page = `${page}: ${view}`;
  return page ? `${page} - ${APP_TITLE}` : APP_TITLE;
}
