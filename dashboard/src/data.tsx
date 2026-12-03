import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { Bundle, Manifest, OrdersDoc } from "./types";
import { releaseProblem } from "./lib/release";
import { activeProblem, fetchVerified, type Active } from "./lib/active";

interface Loaded {
  bundle: Bundle;
  manifest: Manifest;
  /** True when every data file matched the SHA-256 recorded for its release; false when this browser context cannot hash. */
  verified: boolean;
}

const DataContext = createContext<Loaded | null>(null);
const base = () => import.meta.env.BASE_URL;
/** Where release folders live: the data folder under the app's base path. */
const dataBase = () => `${base()}data/`;

async function getBytes(url: string): Promise<ArrayBuffer> {
  const response = await fetch(url, { cache: "no-store" });
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  return response.arrayBuffer();
}

/** The active-release record: the one mutable file, fetched fresh. Everything else is read from the release folder it names. */
async function getActive(): Promise<Active> {
  const response = await fetch(`${base()}data/active.json`, { cache: "no-store" });
  if (!response.ok) throw new Error(`data/active.json: ${response.status}`);
  const active = (await response.json()) as unknown;
  const problem = activeProblem(active);
  if (problem) throw new Error(problem);
  return active as Active;
}

let ordersRequest: Promise<OrdersDoc> | null = null;

/** The precedent-orders file, fetched once and only when a page asks for it. */
export function useOrders(): { doc?: OrdersDoc; error?: string } {
  const release = useContext(DataContext)?.bundle.meta.release;
  const [state, setState] = useState<{ doc?: OrdersDoc; error?: string }>({});
  useEffect(() => {
    let live = true;
    ordersRequest ??= getActive().then(async (active) => {
      if (!active.files.orders) throw new Error("This build has no precedent-orders file.");
      const got = await fetchVerified<OrdersDoc>(dataBase(), active, "orders", getBytes);
      if (active.release_id !== got.value.release_id) throw new Error("The orders file is from a different build than the active release. Rebuild and reload.");
      return got.value;
    });
    ordersRequest
      .then((doc) => {
        const problem = releaseProblem({ orders: doc, bundleRelease: release?.id });
        if (live) setState(problem ? { error: problem } : { doc });
      })
      .catch((e: Error) => {
        ordersRequest = null;
        if (live) setState({ error: e.message });
      });
    return () => {
      live = false;
    };
  }, []);
  return state;
}

export function DataProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<Loaded | { error: string } | null>(null);
  useEffect(() => {
    let live = true;
    getActive()
      .then(async (active) => {
        const [bundle, manifest] = await Promise.all([
          fetchVerified<Bundle>(dataBase(), active, "bundle", getBytes),
          fetchVerified<Manifest>(dataBase(), active, "manifest", getBytes),
        ]);
        const problem =
          releaseProblem({ bundle: bundle.value, manifest: manifest.value }) ??
          (bundle.value.meta.release.id !== active.release_id ? `The data file (build ${bundle.value.meta.release.id}) is not the active release (${active.release_id}). Rebuild and reload.` : null);
        if (live) setState(problem ? { error: problem } : { bundle: bundle.value, manifest: manifest.value, verified: bundle.verified && manifest.verified });
      })
      .catch((e: Error) => live && setState({ error: e.message }));
    return () => {
      live = false;
    };
  }, []);
  if (state === null) return <p role="status" className="p-8 text-muted-ink">Loading the saved results…</p>;
  if ("error" in state)
    return (
      <div role="alert" className="m-8 max-w-xl rounded-lg border border-bad bg-bad-soft p-4">
        <h1 className="text-lg">The saved results could not be loaded</h1>
        <p className="mt-1">
          Run <span className="num">python scripts/build_dashboard_data.py</span> and reload. ({state.error})
        </p>
      </div>
    );
  return <DataContext.Provider value={state}>{children}</DataContext.Provider>;
}

export function useData(): Loaded {
  const value = useContext(DataContext);
  if (!value) throw new Error("useData outside DataProvider");
  return value;
}
