import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { Beaker, BookOpen, Database, FileSearch, FlaskConical, GraduationCap, LayoutDashboard, ListFilter, Map, Menu, Rows3, Scale, Search, ShieldCheck, X } from "lucide-react";
import { useData } from "../data";
import { routeTitle } from "../lib/routeTitles";

const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/reliability", label: "Reliability", icon: ShieldCheck },
  { to: "/regions", label: "Regions", icon: Map },
  { to: "/groups", label: "Groups", icon: Rows3 },
  { to: "/lookup", label: "Precedent lookup", icon: ListFilter },
  { to: "/external", label: "External check", icon: FlaskConical },
  { to: "/method", label: "Method and limits", icon: BookOpen },
];

const LARGER = { to: "/larger", label: "Larger data set", icon: Database, end: false };

const ORDERS = { to: "/orders", label: "Precedent orders", icon: FileSearch, end: false };

const SIMILAR = { to: "/similar", label: "Cases like this", icon: Search, end: false };

const CASE_STUDY = { to: "/case-study", label: "Technical case study", icon: GraduationCap, end: false };

const EXPERIMENTS = { to: "/experiments", label: "ML experiments", icon: Beaker, end: false };

interface NavHas { hasLarger: boolean; hasOrders: boolean; hasSimilar: boolean; hasExperiments: boolean; hasLookup: boolean }

function Nav({ onNavigate, hasLarger, hasOrders, hasSimilar, hasExperiments, hasLookup }: { onNavigate?: () => void } & NavHas) {
  const groups = [
    { label: "Project", items: [CASE_STUDY, ...(hasExperiments ? [EXPERIMENTS] : []), NAV[0]] },
    { label: "Explore findings", items: [...(hasLarger ? [LARGER] : []), ...(hasSimilar ? [SIMILAR] : []), NAV[2], NAV[3], ...(hasLookup ? [NAV[4]] : []), ...(hasOrders ? [ORDERS] : [])] },
    { label: "Evidence and limits", items: [NAV[1], NAV[5], NAV[6]] },
  ];
  return (
    <nav aria-label="Main" className="workspace-nav">
      {groups.map((group) => <div className="nav-group" key={group.label}>
      <p className="nav-group-label">{group.label}</p>
      <ul aria-label={group.label} className="m-0 flex list-none flex-col gap-1 p-0">
        {group.items.map(({ to, label, icon: Icon, end }) => (
          <li key={to}>
            <NavLink
              to={to}
              end={end}
              onClick={onNavigate}
              className={({ isActive }) =>
                `workspace-nav-link ${
                  isActive ? "is-current" : ""
                }`
              }
            >
              <Icon size={17} strokeWidth={1.6} aria-hidden />
              {label}
            </NavLink>
          </li>
        ))}
      </ul>
      </div>)}
    </nav>
  );
}

function Brand() {
  return (
    <div className="workspace-brand flex items-center gap-3">
      <span className="brand-mark"><Scale size={23} strokeWidth={1.5} aria-hidden /></span>
      <div className="leading-tight">
        <p className="text-sm font-semibold text-heading">Bail Consistency<br className="hidden lg:block" /> Auditor</p>
        <p className="mt-1 text-xs text-muted-ink">Research tool, read-only</p>
      </div>
    </div>
  );
}

export function Shell() {
  const [open, setOpen] = useState(false);
  const { bundle, manifest } = useData();
  const has: NavHas = { hasLarger: bundle.larger !== null, hasOrders: bundle.orders !== null, hasSimilar: bundle.similar != null, hasExperiments: bundle.experiments != null, hasLookup: bundle.lookup != null };
  const snapshot = bundle.meta.public_snapshot;
  const main = useRef<HTMLElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const { pathname, search } = useLocation();
  // Counts every activation of a navigation link, so a link to the page already open also moves focus.
  const [navTick, setNavTick] = useState(0);
  const lastNav = useRef(`${pathname}|${navTick}`);

  // Client-side navigation does not reload the page, so the title and focus are set here, once, for every route change:
  // the title names the new page, and focus goes to its main heading (or the main region if there is none), so keyboard
  // and screen-reader users do not stay on a removed or unrelated control. Filters, pagination and details toggles do not
  // change the route, so they never reach this code and keep their own local focus.
  useEffect(() => {
    const heading = main.current?.querySelector("h1") ?? null;
    document.title = routeTitle(pathname, heading?.textContent, search);
    const key = `${pathname}|${navTick}`;
    if (key === lastNav.current) return; // first paint, or a view change inside the page: do not take focus from where the person is
    lastNav.current = key;
    const target = heading ?? main.current;
    if (!target) return;
    if (!target.hasAttribute("tabindex")) target.setAttribute("tabindex", "-1");
    target.focus();
  }, [pathname, navTick, search]);

  const closeMenu = () => {
    setOpen(false);
    trigger.current?.focus();
  };
  return (
    <div className="workspace min-h-screen lg:grid lg:grid-cols-[16rem_1fr]">
      <a href="#content" className="skip-link" onClick={(e) => { e.preventDefault(); main.current?.focus(); }}>Skip to content</a>
      <aside className="workspace-sidebar hidden border-r border-border lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col">
        <Brand />
        <Nav onNavigate={() => setNavTick((t) => t + 1)} {...has} />
        <p className="sidebar-note mt-auto text-xs leading-relaxed text-muted-ink">
          Patterns across decided cases only. Not legal advice, and no statement about any individual matter.
          <span className="num mt-2 block break-all">Build {manifest.build_id}</span>
        </p>
      </aside>
      <div className="workspace-body lg:min-w-0" onKeyDown={(e) => { if (e.key === "Escape" && open) closeMenu(); }}>
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-border bg-card/95 px-4 py-3 backdrop-blur lg:hidden">
          <Brand />
          <button
            ref={trigger}
            type="button"
            aria-expanded={open}
            aria-controls={open ? "mobile-nav" : undefined}
            aria-label={open ? "Close menu" : "Open menu"}
            onClick={() => setOpen(!open)}
            className="grid h-11 w-11 place-items-center rounded-lg border border-border-strong"
          >
            {open ? <X size={20} aria-hidden /> : <Menu size={20} aria-hidden />}
          </button>
        </header>
        {open && (
          <div id="mobile-nav" className="border-b border-border bg-card p-4 lg:hidden">
            <Nav onNavigate={() => { setOpen(false); setNavTick((t) => t + 1); }} {...has} />
          </div>
        )}
        <header className="workspace-context hidden lg:flex" aria-label="Current page context">
          <span>Research workspace</span>
          <span className="context-divider" aria-hidden>/</span>
          <span className="text-ink">{routeTitle(pathname, undefined, search).split(" - Bail Consistency Auditor")[0]}</span>
          <span className="context-mode">Decided orders only</span>
        </header>
        <main id="content" ref={main} tabIndex={-1} className="workspace-main mx-auto w-full max-w-[1280px] px-4 py-6 sm:px-8 sm:py-10">
          {bundle.meta.release.profile === "partial" && (
            <p role="status" data-partial-build className="mb-6 rounded-lg border border-accent bg-accent-soft/60 p-3 text-sm font-medium">
              Partial build. Left out on purpose: {bundle.meta.release.omitted.join(", ") || "nothing listed"}. This is not the complete release.
            </p>
          )}
          {bundle.meta.release.profile === "public" && (
            <details open data-public-snapshot className="snapshot-disclosure mb-6">
              <summary>Public snapshot <span className="font-normal text-muted-ink">Aggregate results; individual records excluded</span></summary>
              <p className="mt-2 text-sm" role="status">
              Public snapshot{snapshot ? ` ${snapshot.snapshot_id}` : ""}. Aggregate results only, measured on the project's real data. Left out on purpose: {bundle.meta.release.omitted.join(", ") || "nothing listed"}.
              Figures are measured results. Illustrative examples are labelled separately.
              </p>
            </details>
          )}
          <Outlet />
        </main>
      </div>
    </div>
  );
}
