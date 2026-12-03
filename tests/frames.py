"""Shared synthetic frame builders for audit, IBPS and report tests."""
import numpy as np
import pandas as pd

from bail_auditor.decision.data import EXPORT_COLUMNS


def build_audit_frame(n_per_region=60, regions=("A", "B", "C", "D"), drop_region=None, drop=0.0, seed=0, base=0.65):
    rng = np.random.default_rng(seed)
    crimes = ["Murder", "Fraud or Cheating", "Narcotics"]
    sections = {"Murder": "302;34", "Fraud or Cheating": "420;467", "Narcotics": ""}
    bails = ["Regular", "Anticipatory"]
    priors = ["Yes", "No", "Unknown"]
    rows, i = [], 0
    for region in regions:
        for k in range(n_per_region):
            crime = crimes[k % 3]
            p = base - (drop if region == drop_region else 0.0)
            rows.append(dict(
                case_id=f"bail1200_{i:05d}", source_dataset="bail1200",
                offense_sections=sections[crime], fact_summary="facts",
                court=f"{region} High Court",
                outcome="bail_granted" if rng.random() < p else "bail_denied",
                custody_duration_available=False, custody_duration_days=None,
                bail_type=bails[(k // 3) % 2], bail_cancellation_case=False,
                crime_type=crime, prior_cases=priors[(k // 6) % 3], region=region,
                special_laws="['NDPS Act Section 21']" if crime == "Narcotics" else "[]",
                decision_year=2020,
            ))
            i += 1
    return pd.DataFrame(rows)


PREFIX = {"Kerala": "KLHC", "Jharkhand": "JHHC", "Bombay": "HCBM", "Allahabad": "UPHC"}
STATUTES = [["302 IPC", "34 IPC"], ["420 IPC", "406 IPC"], ["307 IPC"], ["323 IPC", "506 IPC"], ["20 ndps act, 1985"]]


def build_ibps_raw(n_per_court=300, drop_court=None, drop=0.0, seed=0, base=0.7):
    rng = np.random.default_rng(seed)
    rows = []
    for court, prefix in PREFIX.items():
        for i in range(n_per_court):
            p = base - (drop if court == drop_court else 0.0)
            rows.append((f"{prefix}01{i:06d}{2012 + i % 9}", ["regular-bail", "anticipatory-bail"][i % 2],
                         "bail granted" if rng.random() < p else "bail not granted",
                         STATUTES[(i // 2) % len(STATUTES)], [True, False, None][(i // 10) % 3]))
    return pd.DataFrame(rows, columns=["CNR", "bail_type", "outcome", "statutes", "past_criminal_record_exists"])


def build_decision_frame(n_train=240, n_val=60, n_test=100, seed=0, signal=0.8):
    """Masked-text frame with the five export columns, for the decision-model experiment tests."""
    rng = np.random.default_rng(seed)
    pos = ["custody long", "no antecedents", "chargesheet filed", "trial delayed"]
    neg = ["flight risk", "serious injuries", "repeat offender", "witness threatened"]
    rows = []
    for split, n in (("train", n_train), ("val", n_val), ("test", n_test)):
        for i in range(n):
            label = int(rng.random() < 0.6)
            cue = rng.choice(pos if (label == 1) == (rng.random() < signal) else neg)
            rows.append({"case_id": f"c_{split}_{i}", "source_dataset": "bail1200", "split": split,
                         "text": f"accused arrested; {cue}; note {rng.integers(0, 50)}", "label": label})
    return pd.DataFrame(rows, columns=list(EXPORT_COLUMNS))


def build_target_status_table(n_bail=100, n_ildc=8, seed=0, grant_share=0.6, repeated_pairs=2, conflicting_pairs=0, noise=0.15):
    """SYNTHETIC target-status table for the development-benchmark tests: Bail1200-like rows (source_annotated) and ILDC-like rows
    (quarantined), built through the real add_target_status. Texts are invented; nothing here is a research result."""
    from bail_auditor.ingestion.target_status import add_target_status

    rng = np.random.default_rng(seed)
    pos = ["custody was long", "no antecedents recorded", "chargesheet already filed", "trial is delayed", "cooperated with investigation"]
    neg = ["flight risk shown", "serious injuries caused", "repeat offender noted", "witness was threatened", "absconded earlier"]
    rows = []
    for i in range(n_bail):
        label = int(rng.random() < grant_share)
        cues = rng.choice(pos if (label == 1) != (rng.random() < noise) else neg, 2, replace=False)
        rows.append((f"bail1200_{i}", "bail1200", f"Accused number {i} was arrested in matter {rng.integers(0, 10**6)}; {cues[0]}; {cues[1]}.",
                     "bail_granted" if label else "bail_denied"))
    for j in range(repeated_pairs):                                     # same text, same label: one group of two
        src = rows[j]
        rows.append((f"bail1200_rep{j}", "bail1200", src[2], src[3]))
    for j in range(conflicting_pairs):                                  # same text, opposite labels: a conflicting-label group
        src = rows[repeated_pairs + j]
        rows.append((f"bail1200_conf{j}", "bail1200", src[2], "bail_denied" if src[3] == "bail_granted" else "bail_granted"))
    ildc_raw = pd.DataFrame({"name": [f"{1950 + k}_{k}" for k in range(n_ildc)], "label": [k % 2 for k in range(n_ildc)],
                             "text": ["x"] * n_ildc})
    for k in range(n_ildc):
        rows.append((f"ildc_{ildc_raw['name'][k]}", "ildc", f"Appeal {k} concerning bail was heard; flight risk shown.",
                     "bail_granted" if ildc_raw["label"][k] else "bail_denied"))
    unified = pd.DataFrame(rows, columns=["case_id", "source_dataset", "fact_summary", "outcome"])
    unified["court"] = np.where(np.arange(len(unified)) % 2, "A High Court", "B High Court")
    unified["decision_year"] = 2015 + np.arange(len(unified)) % 9
    unified["bail_type"] = np.where(np.arange(len(unified)) % 3, "Regular", "Anticipatory")
    unified["bail_cancellation_case"] = False
    unified["crime_type"] = np.where(np.arange(len(unified)) % 2, "Theft or Robbery", "Narcotics")
    unified["region"] = "R"
    return add_target_status(unified, ildc_raw)
