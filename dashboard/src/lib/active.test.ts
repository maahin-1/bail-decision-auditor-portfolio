import { describe, expect, it } from "vitest";
import { activeProblem, fetchVerified, type Active } from "./active";

const hex = (c: string, n: number) => c.repeat(n);
const good = (): Active => ({
  schema: 1,
  release_id: hex("a", 16),
  profile: "current",
  path: `releases/${hex("a", 16)}-${hex("b", 12)}`,
  files: {
    bundle: { path: "bundle.json", sha256: hex("c", 64), bytes: 5 },
    manifest: { path: "manifest.json", sha256: hex("d", 64), bytes: 5 },
  },
});

describe("activeProblem", () => {
  it("accepts a well-formed record", () => {
    expect(activeProblem(good())).toBeNull();
  });

  it("refuses a missing record, a wrong schema, and a path outside the release folders", () => {
    expect(activeProblem(null)).toMatch(/missing/);
    expect(activeProblem({ ...good(), schema: 2 })).toMatch(/unknown version/);
    expect(activeProblem({ ...good(), path: "../secret" })).toMatch(/outside the release folders/);
    expect(activeProblem({ ...good(), path: "releases/../../x" })).toMatch(/outside the release folders/);
  });

  it("refuses a folder that does not belong to the release it names, an unexpected file and a bad hash", () => {
    expect(activeProblem({ ...good(), path: `releases/${hex("e", 16)}-${hex("b", 12)}` })).toMatch(/does not belong/);
    const odd = good();
    (odd.files as Record<string, unknown>).other = { path: "other.json", sha256: hex("c", 64), bytes: 1 };
    expect(activeProblem(odd)).toMatch(/unexpected file/);
    const bad = good();
    bad.files.bundle.sha256 = "xyz";
    expect(activeProblem(bad)).toMatch(/bad hash/);
  });

  it("requires the data and manifest files", () => {
    const partial = good() as unknown as { files: Record<string, unknown> };
    delete partial.files.manifest;
    expect(activeProblem(partial)).toMatch(/does not list/);
  });
});

const bytesOf = (text: string) => new TextEncoder().encode(text).buffer as ArrayBuffer;

describe("fetchVerified", () => {
  const active = good();
  const text = '{"a":1}';
  const a = { ...active, files: { ...active.files, bundle: { path: "bundle.json", sha256: hex("c", 64), bytes: text.length } } };

  it("parses a file whose size and hash match, and reports that it was verified", async () => {
    const got = await fetchVerified<{ a: number }>("data/", a, "bundle", async () => bytesOf(text), async () => hex("c", 64));
    expect(got).toEqual({ value: { a: 1 }, verified: true });
  });

  it("reads from the release folder named by the active record", async () => {
    const urls: string[] = [];
    await fetchVerified("data/", a, "bundle", async (u) => (urls.push(u), bytesOf(text)), async () => hex("c", 64));
    expect(urls).toEqual([`data/${a.path}/bundle.json`]);
  });

  it("refuses a file with a different hash or size", async () => {
    await expect(fetchVerified("data/", a, "bundle", async () => bytesOf(text), async () => hex("0", 64))).rejects.toThrow(/hash recorded/);
    await expect(fetchVerified("data/", a, "bundle", async () => bytesOf(text + " "), async () => hex("c", 64))).rejects.toThrow(/size recorded/);
  });

  it("still parses, but says it was not verified, when the browser cannot hash", async () => {
    const got = await fetchVerified("data/", a, "bundle", async () => bytesOf(text), async () => null);
    expect(got.verified).toBe(false);
  });

  it("refuses a file the active release does not list", async () => {
    await expect(fetchVerified("data/", a, "orders", async () => bytesOf(text))).rejects.toThrow(/no orders file/);
  });
});
