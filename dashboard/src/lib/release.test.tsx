import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DataProvider } from "../data";
import type { Bundle, Manifest, OrdersDoc } from "../types";
import { releaseProblem } from "./release";
import { syntheticFetch } from "./testData";

const ID = "aaaaaaaaaaaaaaaa";
const bundle = (over: Partial<{ id: string; profile: "current" | "partial" | "public"; orders: boolean }> = {}) =>
  ({ meta: { release: { id: over.id ?? ID, profile: over.profile ?? "current", generation: "parser2+status1", omitted: [] } }, orders: over.orders === false ? null : {} }) as unknown as Bundle;
const manifest = (over: Partial<Manifest> = {}) =>
  ({ build_id: "b", bundle_sha256: "s", bytes: 1, release_id: ID, profile: "current", orders_sha256: "o", sources: {}, ...over }) as Manifest;
const orders = (release_id: string) => ({ release_id }) as unknown as OrdersDoc;

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("releaseProblem", () => {
  it("accepts a bundle, manifest and orders file from one build", () => {
    expect(releaseProblem({ bundle: bundle(), manifest: manifest() })).toBeNull();
    expect(releaseProblem({ orders: orders(ID), bundleRelease: ID })).toBeNull();
  });

  it("refuses a bundle and manifest from different builds", () => {
    expect(releaseProblem({ bundle: bundle({ id: ID }), manifest: manifest({ release_id: "bbbb" }) })).toMatch(/different builds/);
  });

  it("refuses an orders file from another build than the bundle", () => {
    expect(releaseProblem({ orders: orders("bbbb"), bundleRelease: ID })).toMatch(/different build/);
  });

  it("refuses files that carry no build identity (an older build)", () => {
    expect(releaseProblem({ bundle: { meta: {} } as unknown as Bundle, manifest: manifest() })).toMatch(/no build identity/);
    expect(releaseProblem({ bundle: bundle(), manifest: manifest({ release_id: undefined as unknown as string }) })).toMatch(/no build identity/);
    expect(releaseProblem({ orders: orders(undefined as unknown as string), bundleRelease: ID })).toMatch(/no build identity/);
  });

  it("refuses a bundle and manifest that disagree about completeness or about the orders file", () => {
    expect(releaseProblem({ bundle: bundle({ profile: "current" }), manifest: manifest({ profile: "partial" }) })).toMatch(/complete build/);
    expect(releaseProblem({ bundle: bundle({ orders: true }), manifest: manifest({ orders_sha256: undefined }) })).toMatch(/orders file/);
  });

  it("accepts a public snapshot (no orders file) and refuses one whose manifest claims a different profile or an orders file", () => {
    const manifestPublic = manifest({ profile: "public", orders_sha256: undefined });
    expect(releaseProblem({ bundle: bundle({ profile: "public", orders: false }), manifest: manifestPublic })).toBeNull();
    expect(releaseProblem({ bundle: bundle({ profile: "public", orders: false }), manifest: manifest({ profile: "current", orders_sha256: undefined }) })).toMatch(/complete build/);
    expect(releaseProblem({ bundle: bundle({ profile: "public", orders: false }), manifest: manifest({ profile: "public" }) })).toMatch(/orders file/);
  });
});

describe("the page", () => {
  it("shows an error and no figures when the bundle and manifest are from different builds", async () => {
    vi.stubGlobal("fetch", syntheticFetch({ "bundle.json": bundle({ id: ID }), "manifest.json": manifest({ release_id: "bbbbbbbbbbbbbbbb" }) }));
    render(<DataProvider><p>figures</p></DataProvider>);
    await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
    expect(screen.getByRole("alert").textContent).toMatch(/different builds/);
    expect(screen.queryByText("figures")).toBeNull();
  });

  it("shows figures when the files match their recorded hashes and one release", async () => {
    vi.stubGlobal("fetch", syntheticFetch({ "bundle.json": bundle({ orders: false }), "manifest.json": manifest({ orders_sha256: undefined }) }));
    render(<DataProvider><p>figures</p></DataProvider>);
    await waitFor(() => expect(screen.getByText("figures")).toBeTruthy());
  });

  it("refuses a data file whose bytes differ from the hash the active release records", async () => {
    vi.stubGlobal("fetch", syntheticFetch({ "bundle.json": bundle({ orders: false }), "manifest.json": manifest({ orders_sha256: undefined }) }, ["bundle.json"]));
    render(<DataProvider><p>figures</p></DataProvider>);
    await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
    expect(screen.getByRole("alert").textContent).toMatch(/size recorded|hash recorded/);
    expect(screen.queryByText("figures")).toBeNull();
  });

  it("refuses a release whose bundle is not the one the active record names", async () => {
    // the bundle and manifest agree with each other (cccc...) but the active record names another release (dddd...)
    vi.stubGlobal("fetch", syntheticFetch(
      { "bundle.json": bundle({ id: "cccccccccccccccc", orders: false }), "manifest.json": manifest({ release_id: "cccccccccccccccc", orders_sha256: undefined }) },
      [],
      "dddddddddddddddd",
    ));
    render(<DataProvider><p>figures</p></DataProvider>);
    await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
    expect(screen.getByRole("alert").textContent).toMatch(/not the active release/);
  });
});
