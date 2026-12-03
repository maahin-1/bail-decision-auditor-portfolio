import type { Lookup, LookupCase, LookupCell } from "../types";

export interface Selection {
  category: string;
  court: string; // lk.any for all courts
  band: string;
  section: string;
}

export type Result =
  | { status: "ok"; cell: LookupCell; cases: LookupCase[] }
  | { status: "insufficient" };

export const keyOf = (lk: Lookup, s: Selection): string =>
  [s.category, s.court, s.band, s.section].join(lk.separator);

const parts = (lk: Lookup, key: string): string[] => key.split(lk.separator);

export function categories(lk: Lookup): string[] {
  return [...new Set(Object.keys(lk.cells).map((k) => parts(lk, k)[0]))].sort();
}

/** Courts that have enough comparable decided cases in the category, largest first. */
export function courtsFor(lk: Lookup, category: string): { court: string; n: number }[] {
  const out: { court: string; n: number }[] = [];
  for (const [key, cell] of Object.entries(lk.cells)) {
    const [c, court, band, section] = parts(lk, key);
    if (c === category && court !== lk.any && band === lk.any && section === lk.any) out.push({ court, n: cell.n });
  }
  return out.sort((a, b) => b.n - a.n || a.court.localeCompare(b.court));
}

/** Primary IPC sections with enough cases in the category (all courts, any band). */
export function sectionsFor(lk: Lookup, category: string): { section: string; n: number }[] {
  const out: { section: string; n: number }[] = [];
  for (const [key, cell] of Object.entries(lk.cells)) {
    const [c, court, band, section] = parts(lk, key);
    if (c === category && court === lk.any && band === lk.any && section !== lk.any) out.push({ section, n: cell.n });
  }
  return out.sort((a, b) => b.n - a.n || a.section.localeCompare(b.section, undefined, { numeric: true }));
}

export function resolve(lk: Lookup, s: Selection): Result {
  const cell = lk.cells[keyOf(lk, s)];
  if (!cell || cell.n < lk.min_cell) return { status: "insufficient" };
  return { status: "ok", cell, cases: cell.idx.map((i) => lk.cases[i]) };
}

/** Courts that have at least one filled category x court cell, by total, for the coverage map. */
export function coverage(lk: Lookup): { categories: string[]; courts: string[]; n: Map<string, number> } {
  const n = new Map<string, number>();
  const totals = new Map<string, number>();
  for (const [key, cell] of Object.entries(lk.cells)) {
    const [c, court, band, section] = parts(lk, key);
    if (court !== lk.any && band === lk.any && section === lk.any) {
      n.set(`${c}${lk.separator}${court}`, cell.n);
      totals.set(court, (totals.get(court) ?? 0) + cell.n);
    }
  }
  const courts = [...totals.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([c]) => c);
  return { categories: categories(lk), courts, n };
}

export function sentence(cell: LookupCell): string {
  return `Of ${cell.n.toLocaleString("en-US")} comparable decided cases, ${cell.grants.toLocaleString("en-US")} were granted bail.`;
}
