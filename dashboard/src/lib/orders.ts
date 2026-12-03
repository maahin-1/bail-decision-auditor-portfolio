import type { OrderRow, OrdersDoc } from "../types";

export const ANY = "*";
export const PAGE_SIZE = 20;
export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export interface OrderQuery {
  court: string;
  category: string;
  bail: string;
  outcome: string;
}

export interface OrderMatch {
  /** Orders in the chosen court, offense type and bail type, before the outcome filter. */
  groupN: number;
  granted: number;
  enough: boolean;
  /** Rows to list: empty when the group is below the minimum size. */
  rows: OrderRow[];
}

const index = (list: string[], value: string) => (value === ANY ? -1 : list.indexOf(value));

/** Select orders by structured choices only. Below the minimum group size nothing is listed. */
export function matchOrders(doc: OrdersDoc, q: OrderQuery): OrderMatch {
  const court = index(doc.dicts.courts, q.court);
  const category = index(doc.dicts.categories, q.category);
  const bail = index(doc.dicts.bail_types, q.bail);
  const outcome = index(doc.dicts.outcomes, q.outcome);
  const wanted = (v: string, i: number) => v === ANY || i >= 0;
  if (!wanted(q.court, court) || !wanted(q.category, category) || !wanted(q.bail, bail) || !wanted(q.outcome, outcome))
    return { groupN: 0, granted: 0, enough: false, rows: [] };
  const group = doc.rows.filter((r) => (court < 0 || r[0] === court) && (category < 0 || r[1] === category) && (bail < 0 || r[2] === bail));
  const granted = group.filter((r) => r[3] === doc.dicts.outcomes.indexOf("granted")).length;
  const enough = group.length >= doc.min_cell;
  return { groupN: group.length, granted, enough, rows: enough ? group.filter((r) => outcome < 0 || r[3] === outcome) : [] };
}

export const decided = (r: OrderRow) => `${MONTHS[r[5] - 1]} ${r[4]}`;
export const orderUrl = (doc: OrdersDoc, r: OrderRow) => `${doc.base_url}/${r[7]}`;
