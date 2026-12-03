"""A public, aggregate-only presentation snapshot of a built dashboard release.

The local research release (dashboard/public/data) holds material that must not be published: the precedent lookup lists one entry per
Bail1200 record (record id, outcome, year), the region and finding pages list the records behind each court's figure, and the orders file
lists tens of thousands of orders with links. This module derives a second release from a VERIFIED local one by an explicit,
checked transformation:

  * the lookup and the orders file are removed, and the record references under regions and findings are stripped;
  * what remains is checked against a committed key-path schema (public_snapshot_schema_v1.json): a key that is not listed is
    refused wherever it sits; only named positions may carry data-dependent keys, and those keys must look like labels;
  * a content check refuses record ids, case-number-like strings, links, machine paths, e-mail addresses, forbidden keys, over-long
    strings and non-finite numbers;
  * the result is written through the project's own immutable-release mechanism (bundle, manifest, content-addressed folder).

Three identities stay apart. The analysis release id of the original measurement is unchanged (the figures ARE those measurements). The
snapshot has its own `snapshot_id` (a hash of the snapshot's own content) and names the build it was derived from. The application and
the experiments summary have their own identities too.

Every figure in the snapshot was measured on the project's real data by the original pipeline. The only invented text is the five labelled
illustrative examples. What was removed is stated inside the snapshot and shown by the page.
"""
import copy
import hashlib
import json
import math
import re
import shutil
from pathlib import Path

from .active import ActiveError, load_active_json, publish_release, read_active, release_dir, verify_active
from .bundle import PHRASES, write_bundle

SNAPSHOT_SCHEMA = "public_snapshot_v1"
SCHEMA_FILE = Path(__file__).with_name("public_snapshot_schema_v1.json")

REMOVED = {
    "precedent lookup": "One entry per Bail1200 record (record id, outcome, year); removed, so the lookup page is not part of the public snapshot.",
    "precedent orders": "A row per decided order with a link to its public document; removed, so the orders page is not part of the public snapshot.",
    "record references": "The lists of records behind each region's and finding's figure (record id, court, group, year); removed. Counts and rates stay.",
}
OMITTED = ["the case-by-case lookup page", "the order-by-order list page"]   # worded for a reader of the page banner, not as feature names

# keys that may never appear anywhere in the snapshot
FORBIDDEN_KEYS = {"case_id", "case_ids", "cases", "idx", "cnr", "pdf_link", "link", "url", "href", "path", "text", "summary", "fact_summary",
                  "order_uid", "judge", "bench", "case_title", "accused_name", "accused_gender", "email", "hostname", "processor", "platform"}
RECORD_ID = re.compile(r"\b(?:bail1200|ildc|awshc)_[\w-]+", re.IGNORECASE)
CASE_NUMBER = re.compile(r"\b[A-Z]{4}\d{2}-\d{6}-\d{4}\b")
LINK = re.compile(r"(?:https?|ftp)://|www\.", re.IGNORECASE)
PATH = re.compile(r"(?:[A-Za-z]:[\\/]|/Users/|/home/|\\\\|(?:^|[\s\"'(=])/(?:mnt|var|tmp|opt|etc|srv|root|data|workspace|proc)/|~/)", re.IGNORECASE)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
MAX_STRING = 720            # the longest sentence in the current release is 688 characters
MAX_LIST = 120              # the longest list in the current release has 30 items; a list with a number per record (1,200 records) is refused
LABEL_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ()|*&,.'/_+:-]{0,120}$")   # a data-dependent key must look like a label, not a sentence or an id


class SnapshotError(Exception):
    """The release cannot be reduced to a public snapshot, or a snapshot does not pass its checks. Nothing is written."""


def key_paths(node, path="", dynamic=()) -> set:
    """Every key path of a document, with list items collapsed to `[]`. A dict at a path listed in `dynamic` contributes `path/*` for its
    keys instead of naming each one (its keys depend on the data, for example court names)."""
    out = set()
    if isinstance(node, dict):
        for key, value in node.items():
            here = f"{path}/*" if path in dynamic else f"{path}/{key}"
            out.add(here)
            out |= key_paths(value, here, dynamic)
    elif isinstance(node, list):
        for value in node:
            out |= key_paths(value, path + "[]", dynamic)
    return out


def load_schema(path=SCHEMA_FILE) -> dict:
    schema = json.loads(Path(path).read_text(encoding="utf-8"))
    schema["paths"] = set(schema["paths"])
    return schema


def schema_document(bundle: dict, dynamic) -> dict:
    """The schema document for a reviewed snapshot bundle (written to public_snapshot_schema_v1.json for review and commit)."""
    return {"schema": SNAPSHOT_SCHEMA, "dynamic": sorted(dynamic), "paths": sorted(key_paths(bundle, "", tuple(dynamic))),
            "note": "Key paths of the public snapshot bundle. A key path not listed here is refused. `*` stands for a data-dependent label key "
                    "(a court, a category, a source file name) at the dynamic position named above."}


_KEY_PATTERNS = ((LINK, "contains a link"), (PATH, "looks like a machine path"), (EMAIL, "contains an e-mail address"),
                 (RECORD_ID, "contains a record id"), (CASE_NUMBER, "looks like a case number"))


def _walk(node, path, problems):
    if isinstance(node, dict):
        for key, value in node.items():
            low = str(key).lower()
            problems.extend(f"{path}/{key}: a key that {what}" for pat, what in _KEY_PATTERNS if pat.search(str(key)))
            if low in FORBIDDEN_KEYS or any(part in low for part in ("accused_name", "accused_gender", "case_title")):
                problems.append(f"{path}/{key}: forbidden key")
            _walk(value, f"{path}/{key}", problems)
    elif isinstance(node, list):
        if len(node) > MAX_LIST:
            problems.append(f"{path}: a list of {len(node)} items")
        for i, value in enumerate(node):
            _walk(value, f"{path}[{i}]", problems)
    elif isinstance(node, str):
        if RECORD_ID.search(node):
            problems.append(f"{path}: contains a record id")
        if CASE_NUMBER.search(node):
            problems.append(f"{path}: looks like a case number")
        if LINK.search(node):
            problems.append(f"{path}: contains a link")
        if PATH.search(node):
            problems.append(f"{path}: looks like a machine path")
        if EMAIL.search(node):
            problems.append(f"{path}: contains an e-mail address")
        if len(node) > MAX_STRING:
            problems.append(f"{path}: a string of {len(node)} characters (could be source text)")
        low = node.lower()
        problems.extend(f"{path}: forbidden phrase {p!r}" for p in PHRASES if p in low)
    elif isinstance(node, float) and not math.isfinite(node):
        problems.append(f"{path}: non-finite number")


def _labels(node, path, dynamic, problems):
    """Keys at dynamic positions must look like labels (a court, a category, a file name), never an id or a sentence."""
    if isinstance(node, dict):
        if path in dynamic:
            for key in node:
                if not LABEL_KEY.match(str(key)) or RECORD_ID.search(str(key)) or CASE_NUMBER.search(str(key)):
                    problems.append(f"{path}/{key}: a data-dependent key that does not look like a label")
        for key, value in node.items():
            _labels(value, f"{path}/*" if path in dynamic else f"{path}/{key}", dynamic, problems)
    elif isinstance(node, list):
        for value in node:
            _labels(value, path + "[]", dynamic, problems)


def snapshot_problems(bundle: dict, schema: dict | None = None) -> list:
    """Everything that stops a bundle from being a public snapshot (empty = it passes)."""
    schema = schema or load_schema()
    dynamic = tuple(schema["dynamic"])
    problems = []
    if bundle.get("lookup") is not None:
        problems.append("/lookup: the precedent lookup must be removed")
    if bundle.get("orders") is not None:
        problems.append("/orders: the orders summary must be removed")
    release = bundle.get("meta", {}).get("release", {})
    if release.get("profile") != "public":
        problems.append("/meta/release/profile: must be 'public'")
    snap = bundle.get("meta", {}).get("public_snapshot", {})
    if snap.get("schema") != SNAPSHOT_SCHEMA:
        problems.append("/meta/public_snapshot: missing or of a different schema")
    else:
        try:
            if snap.get("snapshot_id") != snapshot_id(bundle):
                problems.append("/meta/public_snapshot/snapshot_id: does not match the snapshot's own content (edited after it was made?)")
        except ValueError:
            problems.append("/: the snapshot holds a non-finite number, so its identity cannot be computed")
    if snap.get("derived_from", {}).get("release_id") != release.get("id"):
        problems.append("/meta/public_snapshot/derived_from/release_id: differs from /meta/release/id")
    if snap.get("kept") != sorted(k for k, v in bundle.items() if k != "meta" and v is not None):
        problems.append("/meta/public_snapshot/kept: does not match the sections the snapshot holds")
    unknown = sorted(key_paths(bundle, "", dynamic) - schema["paths"])
    problems += [f"{p}: not on the key-path schema" for p in unknown[:25]]
    _labels(bundle, "", dynamic, problems)
    _walk(bundle, "", problems)
    return problems


def snapshot_id(bundle: dict) -> str:
    """A hash of the snapshot's own content, computed with the id field empty so the value can be stored inside."""
    body = copy.deepcopy(bundle)
    body.get("meta", {}).get("public_snapshot", {}).pop("snapshot_id", None)
    data = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()[:16]


def _strip_record_references(views) -> int:
    removed = 0
    for view in views:
        if view.get("cases"):
            removed += len(view["cases"])
        view.pop("cases", None)
    return removed


def derive_public_bundle(source_bundle: dict, source_manifest: dict, schema: dict | None = None, check: bool = True) -> tuple:
    """(public bundle, report) from a verified local bundle and its manifest. Raises SnapshotError if the result does not pass.
    `check=False` skips the schema and content checks; it exists only to write the schema document for review (write_schema)."""
    if check:
        schema = schema or load_schema()
    bundle = copy.deepcopy(source_bundle)
    bundle["lookup"] = None
    bundle["orders"] = None
    stripped = _strip_record_references(bundle["regions"]["tested"]) + _strip_record_references(bundle["findings"]["flagged"])
    meta = bundle["meta"]
    meta["release"] = {**meta["release"], "profile": "public", "omitted": sorted(set(meta["release"].get("omitted", [])) | set(OMITTED))}
    meta["public_snapshot"] = {
        "schema": SNAPSHOT_SCHEMA, "snapshot_id": "",
        "derived_from": {"build_id": source_manifest["build_id"], "bundle_sha256": source_manifest["bundle_sha256"], "release_id": source_manifest["release_id"],
                         "profile": source_manifest["profile"]},
        "removed": REMOVED,
        "kept": sorted(k for k, v in bundle.items() if k != "meta" and v is not None),
        "measured_on_real_data": "Every figure in this snapshot was measured on the project's real data by the original pipeline. The only invented text is the "
                                 "five illustration sentences, which are labelled as paraphrases. Per-record material was removed, not replaced.",
        "inputs_note": "meta.sources lists the hashes of the private inputs of the original release. They identify those inputs; this repository does not "
                       "contain them and cannot rebuild the snapshot from them.",
    }
    meta["public_snapshot"]["snapshot_id"] = snapshot_id(bundle)
    if check:
        problems = snapshot_problems(bundle, schema)
        if problems:
            raise SnapshotError("the snapshot does not pass its checks: " + "; ".join(problems[:8]))
    return bundle, {"record_references_removed": stripped, "snapshot_id": meta["public_snapshot"]["snapshot_id"]}


# positions whose keys depend on the data (a comparison cell label, a court name, a source file name); everything else is a fixed field name
DYNAMIC_POSITIONS = ("/similar/cells", "/larger/gap_variants/variants[]/rates", "/meta/sources")


def write_schema(source_data_dir, out_path=SCHEMA_FILE) -> dict:
    """Write the key-path schema of the snapshot derived from the (verified) local release, for REVIEW before it is committed. The checks
    then hold every later snapshot to exactly those paths."""
    problems = verify_active(source_data_dir)
    if problems:
        raise SnapshotError("the source release does not verify: " + "; ".join(problems[:3]))
    bundle, _ = derive_public_bundle(load_active_json(source_data_dir, "bundle"), load_active_json(source_data_dir, "manifest"), check=False)
    doc = schema_document(bundle, DYNAMIC_POSITIONS)
    Path(out_path).write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return doc


def build_public_snapshot(source_data_dir, out_dir, staging_dir) -> dict:
    """Verify the local release at `source_data_dir`, derive the public snapshot and publish it as an immutable release in `out_dir`."""
    problems = verify_active(source_data_dir)
    if problems:
        raise SnapshotError("the source release does not verify: " + "; ".join(problems[:3]))
    bundle = load_active_json(source_data_dir, "bundle")
    manifest = load_active_json(source_data_dir, "manifest")
    public, report = derive_public_bundle(bundle, manifest)
    staging = Path(staging_dir)
    write_bundle(public, staging, orders=None)
    try:
        active = publish_release(staging, out_dir)
    except ActiveError as exc:
        raise SnapshotError(str(exc)) from exc
    for older in (Path(out_dir) / "releases").iterdir():     # a public folder keeps only the active release (verify_public_release refuses others)
        if older.name != Path(active["path"]).name:
            shutil.rmtree(older)
    built = json.loads((Path(out_dir) / active["path"] / "manifest.json").read_text(encoding="utf-8"))
    return {**report, "active": active["path"], "build_id": built["build_id"], "release_id": built["release_id"], "bytes": built["bytes"],
            "derived_from_build_id": manifest["build_id"]}


def verify_public_release(data_dir) -> list:
    """Problems with a public release folder: its immutable-release checks, the folder holds only the active release and its two listed
    files, then the snapshot checks on the bundle and the content checks on the manifest."""
    problems = verify_active(data_dir)
    if problems:
        return problems
    root = Path(data_dir)
    active = read_active(data_dir)
    if "orders" in active["files"]:
        problems.append("orders: a public release must not carry an orders file")
    parts = Path(active["path"]).parts
    if len(parts) != 2 or parts[0] != "releases" or ".." in parts or Path(active["path"]).is_absolute():
        return problems + [f"active.json: the release path {active['path']!r} is not releases/<name>"]
    top = sorted(p.name for p in root.iterdir())
    if top != ["active.json", "releases"]:
        problems.append(f"the data folder must hold only active.json and releases, found {top}")
    others = sorted(p.name for p in (root / "releases").iterdir() if p.name != parts[1])
    if others:
        problems.append(f"releases/ holds releases other than the active one: {others}")
    listed = sorted(entry["path"] for entry in active["files"].values())
    present = sorted(p.name for p in release_dir(data_dir, active).iterdir())
    if present != listed:
        problems.append(f"the release folder must hold exactly the listed files {listed}, found {present}")
    problems += snapshot_problems(load_active_json(data_dir, "bundle"))
    manifest_problems = []
    _walk(load_active_json(data_dir, "manifest"), "/manifest", manifest_problems)
    return problems + manifest_problems