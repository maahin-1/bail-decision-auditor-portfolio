// Test helpers: read the data files of the active release and serve them the way the page fetches them.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { Active } from "./active";

export type DataName = "bundle.json" | "manifest.json" | "orders.json";
// The data folder the tests read. By default the local research release (dashboard/public/data, built from private inputs). Set
// DASHBOARD_DATA_DIR to test against another folder, for example the public snapshot installed by scripts/install_public_snapshot.py.
const dataDir = process.env.DASHBOARD_DATA_DIR ? resolve(process.env.DASHBOARD_DATA_DIR) : resolve(__dirname, "../../public/data");
const sha = (text: string) => createHash("sha256").update(text).digest("hex");

export function activeRecord(): Active {
  return JSON.parse(readFileSync(resolve(dataDir, "active.json"), "utf-8")) as Active; // run `python scripts/build_dashboard_data.py` first
}

/** The text of one file of the active release. */
export function readData(name: DataName): string {
  return readFileSync(resolve(dataDir, activeRecord().path, name), "utf-8");
}

/** What the data under test contains. The full local release has everything; the public snapshot has no per-record sections, so a test
 *  that exercises one of them is skipped (visibly, as skipped) when that section is absent, never silently passed. */
export function capabilities() {
  const bundle = JSON.parse(readData("bundle.json")) as { lookup: unknown; orders: unknown; similar: unknown; larger: unknown; experiments?: unknown;
    regions: { tested: { cases?: unknown[] }[] }; meta: { release: { profile: string } } };
  return {
    profile: bundle.meta.release.profile,
    lookup: bundle.lookup != null,
    orders: bundle.orders != null && "orders" in activeRecord().files,
    similar: bundle.similar != null,
    larger: bundle.larger != null,
    experiments: bundle.experiments != null,
    recordReferences: bundle.regions.tested.some((r) => (r.cases?.length ?? 0) > 0),
  };
}

function respond(text: string): Response {
  const bytes = Buffer.from(text, "utf-8");
  return {
    ok: true,
    status: 200,
    json: async () => JSON.parse(text),
    arrayBuffer: async () => bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength),
  } as unknown as Response;
}

/** A fetch stand-in for the page. `overrides` replace a file's content (the active record is recomputed so its hash still matches);
 *  `tamper` serves a file whose bytes differ from the hash the active record holds. */
export function dataFetch(overrides: Partial<Record<DataName, unknown>> = {}, tamper: DataName[] = [], activeOverride?: Partial<Active>) {
  const real = activeRecord();
  const texts: Partial<Record<DataName, string>> = {};
  const files: Record<string, { path: string; sha256: string; bytes: number }> = {};
  for (const entry of Object.values(real.files)) {
    const name = entry.path as DataName;
    texts[name] = name in overrides ? JSON.stringify(overrides[name]) : readData(name);
    files[name.replace(".json", "")] = { path: name, sha256: sha(texts[name]!), bytes: Buffer.byteLength(texts[name]!) };
  }
  const active = { ...real, files, ...activeOverride };
  return async (url: string) => {
    const u = String(url);
    if (u.endsWith("active.json")) return respond(JSON.stringify(active));
    const name = u.split("/").pop() as DataName;
    const text = texts[name];
    if (text === undefined || !u.endsWith(`data/${active.path}/${name}`)) return { ok: false, status: 404 } as Response;   // the real server 404s on a wrong path
    return respond(tamper.includes(name) ? text + " " : text);
  };
}

/** A fetch stand-in for a release made in the test itself (no built data needed). The release id is taken from the bundle's meta. */
export function syntheticFetch(docs: Partial<Record<DataName, unknown>>, tamper: DataName[] = [], releaseId?: string) {
  const bundle = docs["bundle.json"] as { meta?: { release?: { id?: string } } } | undefined;
  const id = releaseId ?? bundle?.meta?.release?.id ?? "aaaaaaaaaaaaaaaa";
  const texts: Partial<Record<DataName, string>> = {};
  const files: Record<string, { path: string; sha256: string; bytes: number }> = {};
  for (const [name, doc] of Object.entries(docs) as [DataName, unknown][]) {
    texts[name] = JSON.stringify(doc);
    files[name.replace(".json", "")] = { path: name, sha256: sha(texts[name]!), bytes: Buffer.byteLength(texts[name]!) };
  }
  const active = { schema: 1, release_id: id, profile: "current", path: `releases/${id}-000000000000`, files };
  return async (url: string) => {
    const u = String(url);
    if (u.endsWith("active.json")) return respond(JSON.stringify(active));
    const name = u.split("/").pop() as DataName;
    const text = texts[name];
    if (text === undefined || !u.endsWith(`data/${active.path}/${name}`)) return { ok: false, status: 404 } as Response;
    return respond(tamper.includes(name) ? text + " " : text);
  };
}
