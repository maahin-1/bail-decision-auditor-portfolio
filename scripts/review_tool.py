"""Human-review tooling: frozen plans, stratified samples, blinded sheets, effective-sample ledger, validation, scoring.

  python scripts/review_tool.py freeze review_plans/proceeding_type_v1.json --date 2026-12-01 --out artifacts/review/proceeding_type_v1/plan.frozen.json
  python scripts/review_tool.py draw   artifacts/review/proceeding_type_v1/plan.frozen.json --frame artifacts/review/frames/review_frame_four_court_v2/frame.parquet \\
                                       --frame-manifest artifacts/review/frames/review_frame_four_court_v2/manifest.json [--bind-column <reference column>]
  python scripts/review_tool.py sheet  artifacts/review/proceeding_type_v1/plan.frozen.json
  python scripts/review_tool.py ledger artifacts/review/proceeding_type_v1/plan.frozen.json [--unusable-file unusable.csv]
  python scripts/review_tool.py validate artifacts/review/proceeding_type_v1/sheet_R1.csv --require-human
  python scripts/review_tool.py score  artifacts/review/proceeding_type_v1/sheet_R1.csv --frame <frame.parquet> --screen-column cancellation_status --ontology proposed_v1
  python scripts/review_tool.py score  artifacts/review/proceeding_type_v1/sheet_R1.csv --frame <frame.parquet> --field bail_type --reference-column bail_type
  python scripts/review_tool.py score  artifacts/review/proceeding_type_v1/sheet_AI.csv --frame <frame.parquet> --mode ai-diagnostic

Tooling only: it never fills a label. `freeze` refuses a plan with any empty required field (sample sizes, margins, pass and abstain
rules, approver are decisions for a legal or domain reviewer, not defaults). `draw` refuses an unfrozen or edited plan, or a frame that
differs from its manifest. `sheet` blinds the sample and ties every item to the draw (sample_id). `ledger` records which drawn orders
are usable and which reserves were activated. `score` re-verifies the frame (and its manifest, when the draw named one: pass
--frame-manifest) against the draw, re-derives the ledger from the draw, joins only items of one draw, scores only the active items, compares
only labels in one label space (the cancellation screen goes through an explicit ontology) and counts only human rows; `--mode
ai-diagnostic` reports counts and agreement for a model-read sheet and can never satisfy a human gate. Everything is written under
artifacts/review/ (gitignored) because sheets carry order text. Nothing is overwritten.
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.awsdata import annotation, sampling  # noqa: E402
from bail_auditor.awsdata.identity import add_order_uid  # noqa: E402
from bail_auditor.awsdata.pdfs import read_pdf  # noqa: E402

EXCERPT_HEAD, EXCERPT_TAIL = 1500, 1500
UNREADABLE_PREFIXES = ("[order file", "[order has no extractable text]")


def _write_new(path: Path, text: str) -> None:
    if path.exists():
        raise FileExistsError(f"{path} exists; write a new version instead of overwriting")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _with_uid(frame: pd.DataFrame) -> pd.DataFrame:
    return frame if "order_uid" in frame.columns else add_order_uid(frame)


def cmd_freeze(args) -> int:
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    frozen = sampling.freeze(plan, args.date)
    _write_new(Path(args.out), json.dumps(frozen, indent=2) + "\n")
    print(f"frozen {frozen['plan_id']} sha256 {frozen['plan_sha256']}")
    return 0


def cmd_draw(args) -> int:
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    frame = _with_uid(pd.read_parquet(args.frame))
    manifest = json.loads(Path(args.frame_manifest).read_text(encoding="utf-8")) if args.frame_manifest else None
    out = Path(args.plan).parent
    for name in ("sample.parquet", "sample_report.json"):
        if (out / name).exists():
            raise FileExistsError(f"{out / name} exists; write a new plan id instead of overwriting")
    sample, report = sampling.draw(frame, plan, strict=args.strict, frame_manifest=manifest, bind_columns=args.bind_column or ())
    _write_new(out / "sample_report.json", json.dumps(report, indent=2) + "\n")
    sample.to_parquet(out / "sample.parquet", index=False)
    print(json.dumps({"orders": int(len(sample)), "sample_id": report["sample_id"], "shortfalls": report["shortfalls"],
                      "reserve_shortfalls": report["reserve_shortfalls"]}, indent=2))
    return 0


def excerpt(path: str) -> str:
    """Head and tail of the order text, for a reviewer. A file that cannot be read gives an explicit marker, never an empty cell."""
    got = read_pdf(Path(path))
    if got.state != "ok":
        return f"[order file {got.state}]"
    text = " ".join(" ".join(got.pages).split())
    if len(text) <= EXCERPT_HEAD + EXCERPT_TAIL:
        return text or "[order has no extractable text]"
    return text[:EXCERPT_HEAD] + " [...] " + text[-EXCERPT_TAIL:]


def cmd_sheet(args) -> int:
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    sampling.check_frozen(plan)
    out = Path(args.plan).parent
    sample = pd.read_parquet(out / "sample.parquet")
    report = json.loads((out / "sample_report.json").read_text(encoding="utf-8"))
    if report["plan_sha256"] != plan["plan_sha256"]:
        raise ValueError("the sample report belongs to another plan")
    if "path" not in sample.columns or "document_ref" not in sample.columns:
        raise ValueError("the sample needs `path` (local PDF) and `document_ref` (where the reviewer opens the full order)")
    sampling.verify_report(report)
    excerpts = [excerpt(p) for p in sample["path"]]
    sample = sample.assign(order_excerpt=excerpts, excerpt_state=["unreadable" if e.startswith(UNREADABLE_PREFIXES) else "ok" for e in excerpts])
    # only what the sheet and key need: a real frame carries measurements (mapped, bail_type, cancellation_status) that the blinding guard
    # in make_sheet refuses, and none of them belongs on a reviewer's sheet
    sample = sample[["order_uid", "stratum", "is_reserve", "order_excerpt", "document_ref", "excerpt_state"]]
    sheet, key = annotation.make_sheet(sample, plan["plan_sha256"], report["sample_id"])
    sheet_path, key_path = out / "sheet_blank.csv", out / "key.csv"
    for path in (sheet_path, key_path):
        if path.exists():
            raise FileExistsError(f"{path} exists; not overwritten")
    sheet.to_csv(sheet_path, index=False)
    key.to_csv(key_path, index=False)
    print(f"wrote {sheet_path.name} ({len(sheet)} items, every reviewer field blank) and {key_path.name} (private)")
    return 0


def cmd_ledger(args) -> int:
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    sampling.check_frozen(plan)
    out = Path(args.plan).parent
    sample = pd.read_parquet(out / "sample.parquet")
    report = json.loads((out / "sample_report.json").read_text(encoding="utf-8"))
    if report["plan_sha256"] != plan["plan_sha256"]:
        raise ValueError("the sample report belongs to another plan")
    unusable = {}
    key_path = out / "key.csv"
    if key_path.exists():
        key = pd.read_csv(key_path, dtype=str, keep_default_na=False)
        unusable.update({r.order_uid: "excerpt " + r.excerpt_state for r in key.itertuples() if r.excerpt_state != "ok"})
    if args.unusable_file:
        extra = pd.read_csv(args.unusable_file, dtype=str, keep_default_na=False)
        reason = extra["reason"] if "reason" in extra.columns else pd.Series("listed unusable", index=extra.index)
        unusable.update(dict(zip(extra["order_uid"], reason)))
    ledger = sampling.build_ledger(sample, report, unusable)
    _write_new(out / "ledger.json", json.dumps(ledger, indent=2) + "\n")
    print(json.dumps({"active": len(ledger["active"]), "counts": ledger["counts"], "unreplaced_primaries": len(ledger["unreplaced_primaries"])}, indent=2))
    return 0


def cmd_validate(args) -> int:
    sheet = pd.read_csv(args.sheet, dtype=str, keep_default_na=False)
    problems = annotation.validate_sheet(sheet, require_human=args.require_human, require_complete=args.require_complete)
    for problem in problems:
        print("PROBLEM:", problem, file=sys.stderr)
    print("sheet is acceptable" if not problems else f"{len(problems)} problems")
    return 1 if problems else 0


def cmd_score(args) -> int:
    sheet = pd.read_csv(args.sheet, dtype=str, keep_default_na=False)
    here = Path(args.sheet).parent
    ai = args.mode == "ai-diagnostic"
    problems = annotation.validate_sheet(sheet, require_human=not ai)
    if problems:
        print("REFUSED: the sheet is not acceptable" + ("" if ai else " as a human-read sheet") + ": " + "; ".join(problems), file=sys.stderr)
        return 2
    key = pd.read_csv(Path(args.key) if args.key else here / "key.csv", dtype=str, keep_default_na=False)
    ledger = json.loads(Path(args.ledger or here / "ledger.json").read_text(encoding="utf-8"))
    report = json.loads(Path(args.report or here / "sample_report.json").read_text(encoding="utf-8"))
    frame = _with_uid(pd.read_parquet(args.frame))
    manifest = json.loads(Path(args.frame_manifest).read_text(encoding="utf-8")) if args.frame_manifest else None
    sampling.verify_bound_frame(frame, report, manifest=manifest)       # re-verified now: the frame must be the content the sample was drawn from
    annotation.verify_lineage(sheet, key, ledger, report=report)
    if ai:
        result = annotation.ai_diagnostic(sheet, key, ledger, report=report)
    elif args.screen_column:
        if not args.ontology:
            raise annotation.AnnotationError("--screen-column needs an explicit --ontology; the screen and proceeding_type are different label spaces")
        screen = sampling.bound_series(frame, report, args.screen_column, manifest=manifest)
        result = annotation.score_cancellation_screen(sheet, key, screen, ledger=ledger, ontology=annotation.ONTOLOGIES[args.ontology], report=report)
    else:
        if not (args.field and args.reference_column):
            raise annotation.AnnotationError("give --field and --reference-column (same label space), or --screen-column with --ontology")
        reference = sampling.bound_series(frame, report, args.reference_column, manifest=manifest)
        result = annotation.score_against(sheet, key, reference, args.field, ledger=ledger, report=report)
    print(json.dumps(result, indent=2, default=str))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("freeze"); p.add_argument("plan"); p.add_argument("--date", required=True); p.add_argument("--out", required=True); p.set_defaults(fn=cmd_freeze)
    p = sub.add_parser("draw"); p.add_argument("plan"); p.add_argument("--frame", required=True); p.add_argument("--frame-manifest"); p.add_argument("--strict", action="store_true")
    p.add_argument("--bind-column", action="append", help="an extra frame column a scorer will use as a reference (bound to the draw; repeatable)"); p.set_defaults(fn=cmd_draw)
    p = sub.add_parser("sheet"); p.add_argument("plan"); p.set_defaults(fn=cmd_sheet)
    p = sub.add_parser("ledger"); p.add_argument("plan"); p.add_argument("--unusable-file"); p.set_defaults(fn=cmd_ledger)
    p = sub.add_parser("validate"); p.add_argument("sheet"); p.add_argument("--require-human", action="store_true"); p.add_argument("--require-complete", action="store_true"); p.set_defaults(fn=cmd_validate)
    p = sub.add_parser("score"); p.add_argument("sheet"); p.add_argument("--key"); p.add_argument("--ledger"); p.add_argument("--report"); p.add_argument("--frame", required=True); p.add_argument("--frame-manifest")
    p.add_argument("--mode", choices=["human", "ai-diagnostic"], default="human")
    p.add_argument("--field", choices=list(annotation.FIELDS)); p.add_argument("--reference-column")
    p.add_argument("--screen-column"); p.add_argument("--ontology", choices=sorted(annotation.ONTOLOGIES)); p.set_defaults(fn=cmd_score)
    args = parser.parse_args(argv)
    try:
        return args.fn(args)
    except (sampling.PlanError, annotation.AnnotationError, FileExistsError, FileNotFoundError, ValueError) as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
