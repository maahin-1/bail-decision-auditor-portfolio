"""Build the dashboard data bundle from the saved artifacts (design spec 2026-10-18; release rules 2026-11-11).

Reads only saved, hash-verified files. Refuses (exit 2, nothing written) if an artifact fails its hash check, the
unified case table is not the file the audit ran on, a required input is missing, the inputs do not belong to one
measurement generation (parser2, the current one), or the finished bundle fails the framing checks.

Profiles:
  current (default)  every section and input is required; the --no-* switches are not allowed.
  partial            sections may be left out; the bundle says so (meta.release.omitted) and the page shows it.
Mixed generations are refused in both profiles whenever the inputs to compare are present.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.dashboard.active import ActiveError, publish_release  # noqa: E402
from bail_auditor.dashboard.bundle import BundleError, build_bundle, write_bundle  # noqa: E402
from bail_auditor.dashboard.larger import LargerError  # noqa: E402
from bail_auditor.dashboard.orders import OrdersError, apply_bail_type, build_orders  # noqa: E402
from bail_auditor.dashboard.release import (PROFILES, ReleaseError, check_gap_lineage, check_orders_lineage,  # noqa: E402
                                            missing_inputs, reconcile, sha256_file)
from bail_auditor.dashboard.similar import SimilarError, build_similar  # noqa: E402
from bail_auditor.report.loader import IntegrityError  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
AW = ROOT / "artifacts" / "awsdata"


def _json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--profile", choices=PROFILES, default="current")
    parser.add_argument("--artifacts", default=str(ROOT / "artifacts" / "phase3"))
    parser.add_argument("--external", default=str(ROOT / "artifacts" / "ibps_replication"))
    parser.add_argument("--decision", default=str(ROOT / "artifacts" / "decision_experiment" / "decision_experiment.json"))
    parser.add_argument("--unified", default=str(ROOT / "data" / "processed" / "unified_cases.csv"))
    # The current generation (parser2+status1): offence sections from the corrected reader, cancellation status read from each heading,
    # inclusion policy cancellation_screened. The four-court comparison, its strict Kerala reading, the eight-court card.
    parser.add_argument("--larger-standardized", default=str(AW / "standardized_v2_validated4_parser2_status1_ruleB" / "standardized.json"))
    parser.add_argument("--larger-sensitivity", default=str(AW / "standardized_v2_validated4_parser2_status1_ruleA" / "standardized.json"),
                        help="same comparison with the strict bail-type rule for Kerala")
    parser.add_argument("--larger-ladder", default=str(AW / "ladder_v2.json"))
    parser.add_argument("--larger-ladder-assessment", default=str(ROOT / "assessments" / "ladder_v2_assessment_v1.json"),
                        help="versioned validity assessment of the ladder (committed package; it names the ladder result by hash, and the "
                             "build refuses it for a different result); without one the ladder is shown as not valid evidence")
    parser.add_argument("--larger-wider", default=str(AW / "standardized_v2_validated8_parser2_status1_ruleB" / "standardized.json"),
                        help="all courts that passed the label check, shown as not comparable")
    parser.add_argument("--larger-wider-features", default=str(AW / "features_v2_validated8_parser2_status1_ruleB.parquet"))
    parser.add_argument("--larger-selection", default=str(AW / "selection" / "selection.json"),
                        help="how orders without a recorded outcome change each court's crude rate")
    parser.add_argument("--larger-gap-variants", default=str(AW / "sensitivity_v2_parser2_status1" / "sensitivity.json"),
                        help="the four-court gap under the pre-fixed alternative adjustments, run on the current features table")
    # The earlier section reader, kept as the record of the change (historical, not current).
    parser.add_argument("--larger-resections", default=str(AW / "resections_v2.json"))
    parser.add_argument("--larger-before-b", default=str(AW / "standardized_v2_validated4_ruleB" / "standardized.json"))
    parser.add_argument("--larger-before-a", default=str(AW / "standardized_v2_validated4_ruleA" / "standardized.json"))
    # The corrected reader without any cancellation status (the earlier assumption), kept as the record of what the status step changed.
    parser.add_argument("--larger-parser2-b", default=str(AW / "standardized_v2_validated4_parser2_ruleB" / "standardized.json"),
                        help="parser2 sections, every order assumed a merits application (historical; also the 'earlier assumption' reading)")
    parser.add_argument("--larger-parser2-a", default=str(AW / "standardized_v2_validated4_parser2_ruleA" / "standardized.json"))
    parser.add_argument("--larger-unknown-std", default=str(AW / "standardized_v2_validated4_parser2_status1_includes_unknown_ruleB" / "standardized.json"),
                        help="the four-court comparison also counting orders whose heading could not be read (sensitivity population)")
    parser.add_argument("--larger-status-summary", default=str(AW / "features_status_v1.json"),
                        help="per-court status counts and eligible counts under each reading")
    parser.add_argument("--proceeding-status", default=str(AW / "proceeding_status_v1.parquet"),
                        help="the status pass the features tables were built from (hashed into the release)")
    parser.add_argument("--no-larger", action="store_true", help="leave the larger-data section out (partial profile only)")
    parser.add_argument("--orders-features", default=str(AW / "features_v2_parser2_status1.parquet"))
    parser.add_argument("--orders-links", default=str(ROOT / "data" / "processed" / "aws_hc" / "bail_tier_a.parquet"))
    parser.add_argument("--orders-bailtype", default=str(AW / "retyped_bailtype.parquet"),
                        help="text-based bail type (strict rule) for courts whose case type mixes regular and anticipatory bail")
    parser.add_argument("--similar-features-b", default=str(AW / "features_v2_validated4_parser2_status1_ruleB.parquet"))
    parser.add_argument("--similar-features-a", default=str(AW / "features_v2_validated4_parser2_status1_ruleA.parquet"),
                        help="strict bail-type rule (differs for Kerala only)")
    parser.add_argument("--similar-standardized", default=str(AW / "standardized_v2_validated4_parser2_status1_ruleB" / "standardized.json"))
    parser.add_argument("--no-similar", action="store_true", help="leave the Cases like this section out (partial profile only)")
    parser.add_argument("--no-orders", action="store_true", help="leave the precedent-orders file out (partial profile only)")
    parser.add_argument("--experiments", default=None,
                        help="public experiments summary written by scripts/export_experiments.py; embedded as the /experiments page's data. Its identity is "
                             "recorded apart from the analysis release id, so adding it changes the build but not the analysis results")
    parser.add_argument("--out", default=str(ROOT / "dashboard" / "public" / "data"))
    args = parser.parse_args(argv)

    try:
        if args.profile == "current":
            switched = [flag for flag, on in (("--no-larger", args.no_larger), ("--no-similar", args.no_similar), ("--no-orders", args.no_orders)) if on]
            if switched:
                raise ReleaseError(f"{', '.join(switched)} not allowed in the current profile; use --profile partial for a partial build")
            absent = missing_inputs({
                "four-court comparison": args.larger_standardized, "strict Kerala reading": args.larger_sensitivity,
                "classifier ladder": args.larger_ladder, "ladder validity assessment": args.larger_ladder_assessment,
                "eight-court card": args.larger_wider,
                "eight-court features": args.larger_wider_features, "selection check": args.larger_selection,
                "gap sensitivity": args.larger_gap_variants, "section-reader record": args.larger_resections,
                "earlier comparison (B)": args.larger_before_b, "earlier comparison (A)": args.larger_before_a,
                "parser2 comparison (B)": args.larger_parser2_b, "parser2 comparison (A)": args.larger_parser2_a,
                "includes-unknown comparison": args.larger_unknown_std, "status summary": args.larger_status_summary,
                "proceeding status": args.proceeding_status,
                "order features": args.orders_features, "order links": args.orders_links, "order bail types": args.orders_bailtype,
                "Cases like this features (B)": args.similar_features_b, "Cases like this features (A)": args.similar_features_a,
                "Cases like this standardised": args.similar_standardized})
            if absent:
                raise ReleaseError("required inputs are missing for the current profile: " + "; ".join(absent))

        # Generation checks: every pair that is present must reconcile. Run before anything is built.
        problems = []
        sources = {}
        want_larger, want_similar, want_orders = not args.no_larger, not args.no_similar, not args.no_orders
        features_b = pd.read_parquet(args.similar_features_b) if (want_larger or want_similar or want_orders) and Path(args.similar_features_b).exists() else None
        features_a = pd.read_parquet(args.similar_features_a) if (want_larger or want_similar) and Path(args.similar_features_a).exists() else None
        main_std = _json(args.larger_standardized) if (want_larger or want_similar) and Path(args.larger_standardized).exists() else None
        use_larger = want_larger and main_std is not None and Path(args.larger_ladder).exists()
        if Path(args.proceeding_status).exists():
            sources["status/proceeding_status_v1"] = args.proceeding_status
        if features_b is not None:
            sources["features/similar_b"] = args.similar_features_b
            if main_std is not None:
                problems += reconcile(main_std, features_b, "four-court comparison")
            if want_similar and Path(args.similar_standardized).exists() and main_std is not None and \
                    sha256_file(args.similar_standardized) != sha256_file(args.larger_standardized):
                problems.append("Cases like this and the four-court comparison use different standardised results")
        if features_a is not None:
            sources["features/similar_a"] = args.similar_features_a
            if Path(args.larger_sensitivity).exists():
                problems += reconcile(_json(args.larger_sensitivity), features_a, "strict Kerala reading")
        if want_larger and Path(args.larger_wider).exists() and Path(args.larger_wider_features).exists():
            sources["features/wider"] = args.larger_wider_features
            problems += reconcile(_json(args.larger_wider), pd.read_parquet(args.larger_wider_features), "eight-court card")
        if (want_larger or want_similar) and Path(args.larger_gap_variants).exists() and main_std is not None and features_b is not None:
            problems += check_gap_lineage(_json(args.larger_gap_variants), main_std, sha256_file(args.similar_features_b))
        orders_raw = None
        if want_orders and Path(args.orders_features).exists():
            orders_raw = pd.read_parquet(args.orders_features)
            sources["features/orders"] = args.orders_features
            if features_b is not None:
                problems += check_orders_lineage(orders_raw, features_b)
        if problems:
            raise ReleaseError("the inputs do not belong to one current generation: " + "; ".join(problems[:8]))

        omitted = []
        larger = None
        if use_larger:
            larger = (args.larger_standardized, args.larger_ladder)
            rest = {"strict": args.larger_sensitivity, "wider": args.larger_wider, "selection": args.larger_selection, "gap": args.larger_gap_variants}
            for name, path in rest.items():
                if not Path(path).exists():
                    omitted.append(f"larger data: {name}")
            larger += (args.larger_sensitivity if Path(args.larger_sensitivity).exists() else None,
                       args.larger_wider if Path(args.larger_wider).exists() else None,
                       args.larger_selection if Path(args.larger_selection).exists() else None,
                       args.larger_gap_variants if Path(args.larger_gap_variants).exists() else None)
            rerun = (args.larger_resections, args.larger_before_b, args.larger_parser2_b, args.larger_before_a, args.larger_parser2_a)
            if all(Path(x).exists() for x in rerun):
                larger += (rerun,)
            else:
                larger += (None,)
                omitted.append("larger data: section-reader record")
            if Path(args.larger_ladder_assessment).exists():
                larger += (args.larger_ladder_assessment,)
            else:
                larger += (None,)
                omitted.append("larger data: ladder validity assessment")
            population = {"earlier": args.larger_parser2_b, "unknown": args.larger_unknown_std, "status": args.larger_status_summary}
            if all(Path(x).exists() for x in population.values()):
                larger += (population,)
            else:
                larger += (None,)
                omitted.append("larger data: cancellation population")
        else:
            omitted.append("larger data")

        orders = None
        if not args.no_orders and orders_raw is not None and Path(args.orders_links).exists():
            links = pd.read_parquet(args.orders_links, columns=["cnr", "decided", "part_year", "court_code", "bench", "pdf_link"])
            features = orders_raw
            if Path(args.orders_bailtype).exists():
                features = apply_bail_type(features, pd.read_parquet(args.orders_bailtype), "bail_type_a")
            orders = build_orders(features, links)
        else:
            omitted.append("precedent orders")

        similar = None
        needed = (args.similar_features_b, args.similar_features_a, args.similar_standardized)
        if not args.no_similar and all(Path(x).exists() for x in needed):
            gap = _json(args.larger_gap_variants) if Path(args.larger_gap_variants).exists() else None
            doc = build_similar(features_b, features_a, _json(args.similar_standardized), gap)
            similar_sources = {"features_b": args.similar_features_b, "features_a": args.similar_features_a, "standardized": args.similar_standardized}
            if gap:
                similar_sources["gap_variants"] = args.larger_gap_variants
            similar = (doc, similar_sources)
        else:
            omitted.append("cases like this")

        release = {"profile": args.profile, "omitted": omitted, "sources": sources}
        if args.profile == "current" and omitted:
            raise ReleaseError("the current profile cannot leave anything out: " + "; ".join(omitted))
        experiments = None
        if args.experiments:
            experiments = (_json(args.experiments), args.experiments)
        else:
            print("NOTE: no --experiments summary given; this build has no /experiments data and the page will say so.", file=sys.stderr)
        bundle = build_bundle(args.artifacts, args.external, args.decision, args.unified, larger=larger, orders=orders,
                              similar=similar, release=release, experiments=experiments)
    except (IntegrityError, BundleError, LargerError, OrdersError, SimilarError, ReleaseError, FileNotFoundError, ValueError, KeyError, OSError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    out = Path(args.out)
    staging = out / ".staging"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        manifest = write_bundle(bundle, staging, orders=orders)
        active = publish_release(staging, out)
    except ActiveError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    for legacy in ("bundle.json", "manifest.json", "orders.json"):       # the flat files of the earlier layout would be ambiguous beside releases/
        (out / legacy).unlink(missing_ok=True)
    print(json.dumps({"out": args.out, "active": active["path"], "build_id": manifest["build_id"], "release_id": manifest["release_id"], "profile": args.profile,
                      "omitted": omitted, "bytes": manifest["bytes"],
                      "lookup_cells": len(bundle["lookup"]["cells"]), "lookup_cases": len(bundle["lookup"]["cases"]), "larger_data": bundle["larger"] is not None, "similar_cells": len(bundle["similar"]["cells"]) if bundle["similar"] else 0, "orders": len(orders["rows"]) if orders else 0,
                      "experiments_id": bundle["meta"]["evidence"].get("experiments", {}).get("id") if bundle["meta"].get("evidence") else None},
                     indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
