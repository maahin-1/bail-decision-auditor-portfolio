import type { Bundle, Manifest, OrdersDoc } from "../types";

/** Why a set of data files must not be shown together, or null when they belong to one build.
 *  Checked before anything is drawn: a bundle from one build next to a manifest or orders file from another would put
 *  figures from different measurement generations on one page. */
export function releaseProblem(parts: { bundle?: Bundle; manifest?: Manifest; orders?: OrdersDoc; bundleRelease?: string }): string | null {
  const { bundle, manifest, orders } = parts;
  if (bundle && manifest) {
    const release = bundle.meta?.release;
    if (!release?.id || !manifest.release_id) return "The data files carry no build identity. Rebuild with python scripts/build_dashboard_data.py.";
    if (release.id !== manifest.release_id) return `The data file (build ${release.id}) and its manifest (build ${manifest.release_id}) are from different builds. Rebuild and reload.`;
    if (release.profile !== manifest.profile) return "The data file and its manifest disagree about whether this is a complete build. Rebuild and reload.";
    if (Boolean(bundle.orders) !== Boolean(manifest.orders_sha256)) return "The data file and its manifest disagree about the precedent-orders file. Rebuild and reload.";
    // The experiments summary has its own identity, kept apart from the analysis release id. The bundle, its meta record and the
    // manifest must all name the same one (or none), so figures from two different benchmark exports are never shown together.
    const inBundle = bundle.experiments?.identity?.experiments_id ?? null;
    const inMeta = bundle.meta?.evidence?.experiments?.id ?? null;
    const inManifest = manifest.evidence?.experiments?.id ?? null;
    if (inBundle !== inMeta || inBundle !== inManifest) return "The data file, its record of the experiments summary and its manifest disagree about the benchmark results shown. Rebuild and reload.";
  }
  if (orders) {
    if (!orders.release_id || !parts.bundleRelease) return "The orders file carries no build identity. Rebuild and reload.";
    if (orders.release_id !== parts.bundleRelease) return `The orders file (build ${orders.release_id}) is from a different build than the data file (${parts.bundleRelease}). Rebuild and reload.`;
  }
  return null;
}
