import type { Similar, SimilarCell } from "../types";

export interface Pick {
  court: string;
  category: string;
  /** "*" for either, otherwise "Regular" or "Anticipatory". */
  bail: string;
}

/** Plain descriptions for the first layer. Offence groups are accusations at bail stage, so each starts "said to have". */
const PLAIN_CATEGORY: Record<string, string> = {
  Murder: "said to have caused a death on purpose",
  "Attempt to Murder": "said to have tried to cause a death",
  "Sexual Offense": "said to have hurt someone's body in a sexual way",
  Kidnapping: "said to have taken a person away by force",
  Narcotics: "said to have had or sold illegal drugs",
  "Dowry or Domestic Violence": "said to have hurt someone at home, or over dowry",
  Extortion: "said to have forced someone to give money",
  "Theft or Robbery": "said to have taken things that are not theirs",
  "Fraud or Cheating": "said to have tricked people to take money",
  "Hurt or Assault": "said to have hurt a person",
};

/** Choice-list text: the official name only (a lawyer's search term, and short enough for a narrow screen). */
export const categoryOption = (name: string): string => name;

/** One-line plain description shown under the choice list. */
export const categoryNote = (name: string): string => (PLAIN_CATEGORY[name] ? `${PLAIN_CATEGORY[name][0].toUpperCase()}${PLAIN_CATEGORY[name].slice(1)}.` : "");

/** Plain description for the sentence that says what was picked. */
export const categoryPlain = (name: string): string => (PLAIN_CATEGORY[name] ? `${name}, ${PLAIN_CATEGORY[name]}` : name);

export const bailLabel = (value: string): string => (value === "*" ? "Both kinds together" : value === "Regular" ? "Regular bail" : "Anticipatory bail");

/** One-line plain description shown under the bail list. */
export const bailNote = (value: string): string =>
  value === "*" ? "Counts both kinds together." : value === "Regular" ? "Asked for after the police have held the person." : "Asked for in case the police may hold the person.";

export const bailName = (value: string): string => (value === "*" ? "regular and anticipatory bail together" : `${value.toLowerCase()} bail`);

export const keyOf = (s: Similar, p: Pick): string => [p.court, p.category, p.bail].join(s.separator);

/** The cell for a choice, or null when no number is shown for it (absent from the data, never zero). */
export const cellFor = (s: Similar, p: Pick): SimilarCell | null => s.cells[keyOf(s, p)] ?? null;

/** Whole number out of 100. Never 0 or 100 unless the count really is none or all, so rounding cannot read as certainty. */
export const outOf100 = (x: { grants: number; n: number }): number => {
  if (x.grants <= 0) return 0;
  if (x.grants >= x.n) return 100;
  return Math.min(99, Math.max(1, Math.round((100 * x.grants) / x.n)));
};

/** Interval in whole numbers out of 100, widened outward so rounding never makes the range look tighter. */
export const range100 = (c: SimilarCell): [number, number] => [Math.max(0, Math.floor(c.low * 100)), Math.min(100, Math.ceil(c.high * 100))];

export interface PeerRow {
  court: string;
  cell: SimilarCell | null;
}

/** The same offence group and bail type in every court, in the data's court order (not sorted by rate). */
export const peers = (s: Similar, p: Pick): PeerRow[] => s.courts.map((c) => ({ court: c.name, cell: cellFor(s, { ...p, court: c.name }) }));

/** Tags for a court's row when its figure rests on a label rule or a guessed bail type. */
export const rowNotes = (cell: SimilarCell | null): ("kerala" | "jharkhand")[] => {
  if (!cell) return [];
  const notes: ("kerala" | "jharkhand")[] = [];
  if (cell.strict || cell.strict_small) notes.push("kerala");
  if (cell.recorded_only || cell.recorded_small) notes.push("jharkhand");
  return notes;
};

/** Pre-filtered link into the precedent-orders page. */
export function ordersLink(p: Pick): string {
  const q = new URLSearchParams({ court: p.court, category: p.category });
  if (p.bail !== "*") q.set("bail", p.bail);
  return `/orders?${q.toString()}`;
}

export type Wobble =
  | { kind: "clear"; court: string; share: number }
  | { kind: "kerala"; rate: number; n: number }
  | { kind: "keralaSmall" }
  | { kind: "jharkhand"; rate: number; sample: number }
  | { kind: "jharkhandSmall"; sample: number }
  | { kind: "gap"; low: number; high: number }
  | { kind: "computers" };

/** The reasons this particular number is fragile, drawn only from facts held in the data. */
export function wobbles(s: Similar, p: Pick, cell: SimilarCell): Wobble[] {
  const out: Wobble[] = [];
  const court = s.courts.find((c) => c.name === p.court);
  if (court?.labelled_share != null) out.push({ kind: "clear", court: p.court, share: Math.round(court.labelled_share * 100) });
  if (cell.strict) out.push({ kind: "kerala", rate: outOf100(cell.strict), n: cell.strict.n });
  else if (cell.strict_small) out.push({ kind: "keralaSmall" });
  if (cell.recorded_only) out.push({ kind: "jharkhand", rate: outOf100(cell.recorded_only), sample: s.rule_sample.n });
  else if (cell.recorded_small) out.push({ kind: "jharkhandSmall", sample: s.rule_sample.n });
  if (s.gap) out.push({ kind: "gap", low: Math.floor(s.gap.low), high: Math.ceil(s.gap.high) });
  out.push({ kind: "computers" });
  return out;
}

/** A starting choice that has a number to show, so the page is never empty on arrival. */
export function defaultPick(s: Similar): Pick {
  const preferred: Pick = { court: s.courts[0].name, category: s.categories.includes("Theft or Robbery") ? "Theft or Robbery" : s.categories[0], bail: s.either };
  if (cellFor(s, preferred)) return preferred;
  const first = Object.keys(s.cells).find((k) => k.endsWith(`${s.separator}${s.either}`)) ?? Object.keys(s.cells)[0];
  const [court, category, bail] = first.split(s.separator);
  return { court, category, bail };
}

/** Read a choice from the address, falling back field by field to values the data knows. */
export function resolvePick(s: Similar, get: (name: string) => string | null): Pick {
  const d = defaultPick(s);
  const court = s.courts.some((c) => c.name === get("court")) ? get("court")! : d.court;
  const category = s.categories.includes(get("category") ?? "") ? get("category")! : d.category;
  const bailParam = get("bail");
  const bail = bailParam && s.bail_types.includes(bailParam) ? bailParam : s.either;
  return { court, category, bail };
}
