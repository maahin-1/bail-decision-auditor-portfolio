"""Run the decision-model calibration experiment (design spec 2026-10-17). Intended for Colab.

Reads decision_cases.csv (masked fact summaries), runs the baseline plus the requested model arms, and writes ONE
aggregate-only file. Per-case probabilities and fine-tuned weights stay in the session.
"""
import argparse
import importlib.util
import json
import platform
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bail_auditor.decision.arms import kev_arm, laya_arm  # noqa: E402
from bail_auditor.decision.data import load_experiment_csv  # noqa: E402
from bail_auditor.decision.experiment import DecisionConfig, run_experiment  # noqa: E402

ARMS = ("laya_zero", "laya_ft", "kev_zero", "kev_ft")
SMOKE_SIZES = {"train": 100, "val": 20, "test": 20}


def environment(smoke: bool) -> dict:
    info = {"python": platform.python_version(), "smoke": smoke}
    try:
        import torch

        info.update(torch=torch.__version__, cuda=bool(torch.cuda.is_available()))
        if torch.cuda.is_available():
            info.update(gpu=torch.cuda.get_device_name(0), bf16=bool(torch.cuda.is_bf16_supported()))
    except ImportError:
        info["torch"] = None
    return info


def on_colab() -> bool:
    return importlib.util.find_spec("google.colab") is not None if importlib.util.find_spec("google") else False


def target_policy(data_path, historical: bool):
    """The export's policy record, or a string saying why the data may not be used. A validated run needs a policy file that
    names the validated mode and the SHA-256 of this very CSV; a historical run says so and is never valid evidence."""
    policy_path = Path(str(data_path) + ".policy.json")
    if not policy_path.exists():
        return (f"{policy_path.name} is missing: the CSV was not made by make_decision_data.py, so its bail targets cannot be shown to "
                "exclude quarantined ILDC rows. Remake it, or pass --historical to reproduce an earlier experiment")
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    import hashlib
    if policy.get("csv_sha256") != hashlib.sha256(Path(data_path).read_bytes()).hexdigest():
        return f"{policy_path.name} does not describe this CSV (hash differs); remake the export"
    if historical:
        return policy if policy.get("mode") == "historical" else "--historical was given but the CSV was made in validated mode"
    if policy.get("mode") != "validated":
        return "this CSV was made in historical mode (ILDC inferred bail targets included); a new experiment needs a validated export"
    return policy


def smoke_subset(frame):
    return pd.concat([frame[frame["split"] == s].head(n) for s, n in SMOKE_SIZES.items()], ignore_index=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True)
    parser.add_argument("--historical", action="store_true",
                        help="reproduce an earlier experiment on a CSV made with make_decision_data.py --historical; never valid evidence")
    parser.add_argument("--out", default="decision_out")
    parser.add_argument("--arms", default="", help=f"comma list from {','.join(ARMS)}; the baseline always runs")
    parser.add_argument("--kev-dir", default="kev")
    parser.add_argument("--work-dir", default="decision_work")
    parser.add_argument("--smoke", action="store_true", help="tiny subset and one epoch: checks the plumbing only")
    parser.add_argument("--allow-local", action="store_true", help="run model arms outside Colab")
    parser.add_argument("--laya-epochs", type=int, default=4)
    parser.add_argument("--kev-epochs", type=int, default=2)
    args = parser.parse_args(argv)

    requested = [a for a in args.arms.split(",") if a]
    unknown = sorted(set(requested) - set(ARMS))
    if unknown:
        print(f"REFUSED: unknown arms {unknown}", file=sys.stderr)
        return 2
    policy = target_policy(args.data, args.historical)
    if isinstance(policy, str):
        print(f"REFUSED: {policy}", file=sys.stderr)
        return 2
    frame = load_experiment_csv(args.data)
    if args.smoke:
        frame = smoke_subset(frame)
    laya_epochs, kev_epochs = (1, 1) if args.smoke else (args.laya_epochs, args.kev_epochs)
    factories = {
        "laya_zero": lambda: laya_arm(False, args.work_dir),
        "laya_ft": lambda: laya_arm(True, args.work_dir, laya_epochs),
        "kev_zero": lambda: kev_arm(False, args.kev_dir, args.work_dir),
        "kev_ft": lambda: kev_arm(True, args.kev_dir, args.work_dir, kev_epochs),
    }
    if requested and not (on_colab() or args.allow_local):
        print("REFUSED: model arms run on Colab only (pass --allow-local to override on a machine you trust)",
              file=sys.stderr)
        return 2
    model_arms = {name: factories[name]() for name in requested}
    name = "decision_experiment_smoke.json" if args.smoke else "decision_experiment.json"
    report = run_experiment(frame, model_arms, DecisionConfig(), args.out, {**environment(args.smoke), "target_policy": policy}, name)
    print(json.dumps({"smoke": args.smoke, "note": "SMOKE RUN, NOT A RESULT" if args.smoke else "full run",
                      "written": str(Path(args.out) / name), "bar_verdicts": report["bar_verdicts"],
                      "baseline": {k: report["arms"]["tfidf_lr_platt"]["raw"][k] for k in ("brier", "ece", "macro_f1")}},
                     indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
