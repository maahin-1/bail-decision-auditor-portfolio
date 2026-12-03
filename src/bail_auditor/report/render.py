import hashlib
import json
import shutil
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from . import views as V
from .checks import check_output

PACKAGE = Path(__file__).resolve().parent
OWNED_DIRS = ("regions", "groups", "static")


class OutputCheckError(Exception):
    """The generated report failed a guardrail check and was not accepted."""


def _environment() -> Environment:
    return Environment(
        loader=FileSystemLoader(PACKAGE / "templates"), autoescape=True, undefined=StrictUndefined,
        trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True,
    )


def _leak_candidates(art) -> list:
    """Per-case source values that must never reach a page."""
    values = set()
    for column in ("special_laws", "ipc_sections_checked"):
        if column in art.annotation_mismatches.columns:
            for v in art.annotation_mismatches[column].dropna().astype(str):
                if len(v) >= 5 and not v.isdigit():
                    values.add(v)
    return sorted(values)


def _clean(out: Path) -> None:
    for page in out.glob("*.html"):
        page.unlink()
    for name in OWNED_DIRS:
        shutil.rmtree(out / name, ignore_errors=True)
    (out / "manifest.json").unlink(missing_ok=True)


def build_report(art, out_dir) -> dict:
    out = Path(out_dir).resolve()
    source = Path(art.directory).resolve()
    if out == source or source in out.parents or out in source.parents:
        raise ValueError("the output directory must be separate from the artifacts directory")
    out.mkdir(parents=True, exist_ok=True)
    _clean(out)

    region_slugs = V.unique_slugs(art.regions["region"])
    group_slugs = V.unique_slugs(art.group_overview["group"])
    if "index" in set(region_slugs.values()) | set(group_slugs.values()):
        raise ValueError("a page name collides with index.html")

    env = _environment()
    shared = {"data_hash_short": art.report["data_sha256"][:16], "has_external": art.external is not None}
    pages = [
        ("index.html", "index.html", {"root": "", "active": "scorecard", "title": "Reliability scorecard",
                                      "sc": V.scorecard_view(art)}),
        ("findings.html", "findings.html", {"root": "", "active": "findings", "title": "Findings",
                                            "fv": V.findings_view(art, region_slugs)}),
        ("regions/index.html", "regions_index.html", {"root": "../", "active": "regions", "title": "Regions",
                                                      "rv": V.regions_index_view(art, region_slugs)}),
        ("groups/index.html", "groups_index.html", {"root": "../", "active": "groups", "title": "Comparison groups",
                                                    "gv": V.groups_index_view(art, group_slugs, region_slugs)}),
        ("method.html", "method.html", {"root": "", "active": "method", "title": "Method and settings",
                                        "mv": V.method_view(art)}),
    ]
    if art.external is not None:
        pages.append(("external.html", "external.html", {"root": "", "active": "external",
                                                         "title": "External check", "ev": V.external_view(art)}))
    for name in sorted(art.regions["region"]):
        pages.append((f"regions/{region_slugs[name]}.html", "region.html",
                      {"root": "../", "active": "regions", "title": f"Region: {name}",
                       "r": V.region_view(art, name, region_slugs)}))
    for name in sorted(art.group_overview["group"]):
        pages.append((f"groups/{group_slugs[name]}.html", "group.html",
                      {"root": "../", "active": "groups", "title": f"Group: {name}",
                       "g": V.group_view(art, name, group_slugs, region_slugs)}))

    for rel, template, context in pages:
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        text = env.get_template(template).render(**shared, **context)
        target.write_bytes(text.encode("utf-8"))
    (out / "static").mkdir(exist_ok=True)
    shutil.copyfile(PACKAGE / "static" / "report.css", out / "static" / "report.css")

    problems = check_output(out, forbidden_values=_leak_candidates(art))
    if problems:
        raise OutputCheckError("; ".join(problems))

    files = {p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in sorted(out.rglob("*")) if p.is_file()}
    manifest = {
        "build_id": art.report["data_sha256"][:16], "source_data_sha256": art.report["data_sha256"],
        "source_files_sha256": art.file_sha256, "pages": len(pages), "files": files,
        "external_files_sha256": art.external.file_sha256 if art.external is not None else None,
    }
    (out / "manifest.json").write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    return manifest
