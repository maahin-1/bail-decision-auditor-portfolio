/** The active-release pointer and verified fetching of the files it names (spec 2026-11-12, immutable assets).
 *
 *  `data/active.json` is the only file that changes between builds. It names one release directory and lists each file's
 *  SHA-256 and size. Files under `data/releases/<release>/` never change, so they can be cached for good; the page fetches
 *  active.json fresh, then only what it names, and refuses a file that does not match its recorded hash. */

export interface ActiveFile {
  path: string;
  sha256: string;
  bytes: number;
}
export interface Active {
  schema: number;
  release_id: string;
  profile: string;
  path: string;
  files: { bundle: ActiveFile; manifest: ActiveFile; orders?: ActiveFile };
}
export type FileKey = "bundle" | "manifest" | "orders";

const RELEASE_PATH = /^releases\/[0-9a-f]{16}-[0-9a-f]{12}$/;
const FILE_NAMES: Record<FileKey, string> = { bundle: "bundle.json", manifest: "manifest.json", orders: "orders.json" };

/** Why an active record cannot be trusted, or null. Checks shape only: a path outside releases/ is refused outright. */
export function activeProblem(value: unknown): string | null {
  const a = value as Partial<Active> | null;
  if (!a || typeof a !== "object") return "The active release record is missing or not an object. Rebuild with python scripts/build_dashboard_data.py.";
  if (a.schema !== 1) return "The active release record has an unknown version. Rebuild and reload.";
  if (typeof a.release_id !== "string" || !a.release_id) return "The active release record names no release.";
  if (typeof a.path !== "string" || !RELEASE_PATH.test(a.path)) return "The active release record points outside the release folders.";
  if (!a.path.startsWith(`releases/${a.release_id}-`)) return "The active release folder does not belong to the release it names.";
  const files = a.files as Record<string, ActiveFile> | undefined;
  if (!files?.bundle || !files?.manifest) return "The active release record does not list the data and manifest files.";
  for (const [key, entry] of Object.entries(files)) {
    if (!(key in FILE_NAMES) || entry.path !== FILE_NAMES[key as FileKey]) return `The active release record lists an unexpected file (${key}).`;
    if (!/^[0-9a-f]{64}$/.test(entry.sha256) || !Number.isInteger(entry.bytes) || entry.bytes < 0) return `The active release record has a bad hash or size for ${key}.`;
  }
  return null;
}

/** SHA-256 of some bytes as lowercase hex, or null when this browser context has no WebCrypto (plain http on a network address). */
export async function sha256Hex(bytes: ArrayBuffer): Promise<string | null> {
  const subtle = globalThis.crypto?.subtle;
  if (!subtle) return null;
  const digest = await subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

export interface Verified<T> {
  value: T;
  /** false when the hash could not be computed here; the release-id checks still apply. */
  verified: boolean;
}

export type BytesFetcher = (url: string) => Promise<ArrayBuffer>;
export type Hasher = (bytes: ArrayBuffer) => Promise<string | null>;

/** Fetch one named file of the active release, check its size and SHA-256 against the record, and parse it. */
export async function fetchVerified<T>(
  base: string,
  active: Active,
  key: FileKey,
  getBytes: BytesFetcher,
  hash: Hasher = sha256Hex,
): Promise<Verified<T>> {
  const entry = active.files[key];
  if (!entry) throw new Error(`The active release has no ${key} file.`);
  const bytes = await getBytes(`${base}${active.path}/${entry.path}`);
  if (bytes.byteLength !== entry.bytes) throw new Error(`${entry.path} does not match the size recorded for this release. Rebuild and reload.`);
  const actual = await hash(bytes);
  if (actual !== null && actual !== entry.sha256) throw new Error(`${entry.path} does not match the hash recorded for this release. Rebuild and reload.`);
  return { value: JSON.parse(new TextDecoder().decode(bytes)) as T, verified: actual !== null };
}
