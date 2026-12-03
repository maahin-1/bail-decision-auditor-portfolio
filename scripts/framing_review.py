"""Framing review (TRD section 5, hard gate): re-run every mechanical framing check on the built outputs and write
docs/framing-review.md. The mechanical part only finds candidates; the notes under "Reading of the hits" are written
by the reviewer after reading each one.

  python scripts/framing_review.py            writes the mechanical part to docs/framing-review.md (keeps existing notes)
"""
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.audit.report import FORBIDDEN_PHRASES  # noqa: E402
from bail_auditor.dashboard.active import load_active_json  # noqa: E402
from bail_auditor.dashboard.bundle import check_bundle  # noqa: E402
from bail_auditor.dashboard.orders import OrdersError, check_orders  # noqa: E402
from bail_auditor.report.checks import EXTRA_FORBIDDEN_PHRASES, check_output  # noqa: E402
from bail_auditor.report.framing import find_inputs, scan_phrases  # noqa: E402

PHRASES = tuple(FORBIDDEN_PHRASES) + EXTRA_FORBIDDEN_PHRASES
OUT = ROOT / "docs" / "framing-review.md"
NOTES_MARK = "## Reading of the hits"


def mechanical() -> dict:
    data = ROOT / "dashboard" / "public" / "data"
    bundle = load_active_json(data, "bundle")                 # verifies the active release's files first
    orders = load_active_json(data, "orders")
    try:
        check_orders(orders)
        orders_problem = None
    except OrdersError as exc:
        orders_problem = str(exc)
    src = ROOT / "dashboard" / "src"
    sources = [p for p in sorted(src.rglob("*.ts*")) if ".test." not in p.name] + [ROOT / "dashboard" / "index.html"]
    return {
        "report_problems": check_output(ROOT / "reports" / "phase4"),
        "bundle_problems": check_bundle(bundle),
        "orders_problem": orders_problem,
        "n_report_pages": len(list((ROOT / "reports" / "phase4").rglob("*.html"))),
        "n_orders": len(orders["rows"]),
        "readme_hits": scan_phrases([ROOT / "README.md", ROOT / "dashboard" / "README.md"] + [p for p in sorted((ROOT / "docs").glob("*.md")) if p.name != "framing-review.md"], PHRASES, root=ROOT),
        "source_hits": scan_phrases(sources, PHRASES, root=ROOT),
        "n_sources": len(sources),
        "inputs": find_inputs(src),
    }


def render(m: dict, notes: str) -> str:
    def status(problems):
        return "no problems" if not problems else f"{len(problems)} problem(s): " + "; ".join(map(str, problems[:5]))

    lines = [
        "# Framing review", "",
        f"Mechanical checks re-run on {date.today().isoformat()} (TRD section 5, hard gate before calling a phase done). "
        "Question asked of every output: could a reader take it as a prediction or advice for one real case?", "",
        "## Mechanical checks", "",
        "| Check | Result |", "| --- | --- |",
        f"| Static report, {m['n_report_pages']} pages: forbidden phrasing, active content, bad links | {status(m['report_problems'])} |",
        f"| Dashboard data bundle: forbidden keys and phrasing, case fields, minimum cell size | {status(m['bundle_problems'])} |",
        f"| Precedent orders file, {m['n_orders']:,} rows: numbers only, bucket keys only | {m['orders_problem'] or 'no problems'} |",
        f"| Dashboard source, {m['n_sources']} files: free-text controls (textarea or text-like input) | "
        f"{'none' if not m['inputs'] else str(len(m['inputs'])) + ' found: ' + '; '.join(i['file'] + ':' + str(i['line']) for i in m['inputs'])} |",
        f"| README and docs files and dashboard source: forbidden phrases ({', '.join(repr(p) for p in PHRASES)}) | "
        f"{len(m['readme_hits'])} hit(s) in README and docs files, {len(m['source_hits'])} in dashboard source |", "",
        "The rendered dashboard is also checked by the guardrail tests in `dashboard/src/guardrails.test.tsx` "
        "(forbidden phrases in every rendered view, no free-text field, safe external links).", "",
        "## Hits", "",
    ]
    hits = m["readme_hits"] + m["source_hits"]
    lines += [f"- `{h['file']}:{h['line']}` ({h['phrase']!r}): {h['excerpt']}" for h in hits] or ["None."]
    return "\n".join(lines) + "\n\n" + (notes or f"{NOTES_MARK}\n\n(not yet written)\n")


def main() -> int:
    notes = ""
    if OUT.exists():
        text = OUT.read_text(encoding="utf-8")
        if NOTES_MARK in text:
            notes = text[text.index(NOTES_MARK):]
    m = mechanical()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(m, notes), encoding="utf-8")
    bad = m["report_problems"] or m["bundle_problems"] or m["orders_problem"] or m["inputs"]
    print(f"written {OUT}; hits: readme {len(m['readme_hits'])}, source {len(m['source_hits'])}; failing checks: {bool(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
