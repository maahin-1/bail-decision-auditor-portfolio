"""Dated records of earlier phases, copied from the Results sections of the private plan documents.

The report renders these; it never recomputes them. Update a constant only by editing it here with
the date the new fact was recorded.
"""

PHASE2_CLASSIFIER = {
    "recorded": "2026-10-06",
    "source": "Phase 2 plan, Results (Colab T4, 3 seeds, 200 test cases)",
    "model_macro_f1": 0.674,
    "baseline_macro_f1": 0.715,
    "min_macro_f1": 0.70,
    "max_below_baseline": 0.02,
}

PHASE2B_REPRESENTATIONS = {
    "recorded": "2026-10-06",
    "source": "Phase 2b plan, Results (1,015 eligible cases)",
    "base_lift": 1.917,
    "tfidf_svd_lift": 1.897,
    "min_lift": 2.0,
}

# Not yet done: flip `done` and add `recorded` only when the owner has actually finished the review.
OWNER_REVIEW = {"done": False}

# Calibration of the outcome classifier's confidence, measured once on the Colab T4 (design spec 2026-10-17):
# calibrated TF-IDF baseline A, 200 test cases, and the open RLCD-trained model Laya against it.
CALIBRATION = {
    "recorded": "2026-10-18",
    "source": "Decision-model experiment plan, Results (Colab T4, 200 test cases)",
    "baseline_brier": 0.182,
    "baseline_ece": 0.065,
    "min_brier_improvement": 0.01,
    "laya_ft_brier": 0.219,
    "laya_ft_difference": -0.037,
}

# Larger-data work (AWS Open Data High Court metadata 2020-2025, run locally; post hoc, outcome labels not
# hand-checked). Copied from the Results sections of the larger-data plan.
LARGER_DATA = {
    "recorded": "2026-10-19",
    "source": "Larger-data plan, Results (local run, High Court metadata 2020-2025)",
    "labelled_orders": 809172,
    "sampled_orders": 66477,
    "eligible_orders": 36547,
    "courts": 8,
    "automated_agreement": 0.976,
    "automated_called": 409,
    "adjusted_low": 0.578,
    "adjusted_high": 0.934,
    "spread_points": 35.5,
    "spread_low": 33.4,
    "spread_high": 37.8,
    "ladder_text_f1": 0.810,
    "ladder_structured_f1": 0.537,
    "ladder_tail_f1": 0.984,
}

# The three verdicts for the larger-data classifier ladder (2026-11-11). Copied from
# artifacts/awsdata/ladder_v2_assessment_v1.json, which names ladder_v2.json by hash; the original result is unchanged.
LADDER_ASSESSMENT = {
    "recorded": "2026-11-11",
    "assessment_version": 1,
    "numerical_gate": True,
    "data_validity_gate": False,
}

# Model reading of the outcome labels in Allahabad, Kerala and Uttarakhand, and the corrected three-court comparison
# (2026-10-27, post hoc). No person has read these orders. Copied from the larger-data plan, Results.
THREE_COURTS = {
    "recorded": "2026-10-27",
    "source": "Larger-data plan, Results (model reading, spot-check and corrected comparison)",
    "read_correct": 352,
    "read_n": 360,
    "read_accuracy": 0.978,
    "second_reader_confirmed": 60,
    "second_reader_n": 60,
    "adjusted_low": 0.764,
    "adjusted_high": 0.897,
    "spread_points": 13.2,
    "spread_low": 11.5,
    "spread_high": 15.0,
    "strict_spread_points": 10.6,
    "strict_spread_low": 8.2,
    "strict_spread_high": 13.0,
    "year_spread_low": 9.5,
    "year_spread_high": 18.4,
}

# Jharkhand "Bail" wording read as granted (fresh-sample check) and the four-court comparison (2026-11-02, post hoc).
# Copied from the larger-data plan, Results.
JHARKHAND_RULE = {
    "recorded": "2026-11-02",
    "sample_n": 150,
    "granted": 150,
    "second_reader_agree": 20,
    "second_reader_n": 20,
    "wilson_low": 0.975,
    "single_reader_only": 130,
    "recorded_share_before": 0.44,
    "recorded_share_after": 0.91,
}
FOUR_COURTS = {
    "recorded": "2026-11-02",
    "adjusted_low": 0.764,
    "adjusted_high": 0.885,
    "spread_points": 12.1,
    "spread_low": 10.3,
    "spread_high": 13.8,
    "year_spread_low": 8.3,
    "year_spread_high": 17.6,
    "strict_spread_points": 10.0,
}

# Current generation (corrected section reader plus cancellation status, "parser2+status1"), 2026-11-12, post hoc and
# descriptive, inclusion policy cancellation_screened. Copied from
# artifacts/awsdata/standardized_v2_validated4_parser2_status1_rule{A,B}/standardized.json. The FOUR_COURTS values above are the
# earlier section reader's figures, kept as history; the corrected reader before any status was read gave 22,509 orders and a
# 10.9-point gap (artifacts/awsdata/standardized_v2_validated4_parser2_rule{A,B}).
FOUR_COURTS_CURRENT = {
    "recorded": "2026-11-12",
    "orders": 22478,
    "adjusted_low": 0.773,
    "adjusted_high": 0.883,
    "spread_points": 11.0,
    "spread_low": 9.3,
    "spread_high": 12.5,
    "year_spread_low": 7.4,
    "year_spread_high": 16.7,
    "strict_spread_points": 8.0,
}

# Gap under the pre-fixed alternative adjustments (2026-11-06, post hoc, one run). Copied from
# artifacts/awsdata/sensitivity_v2/sensitivity.json (variants 1 to 8, on the published table).
GAP_SENSITIVITY = {
    "recorded": "2026-11-06",
    "range_low": 8.6,
    "range_high": 25.4,
    "jharkhand_recorded_only": 62.7,
    "jharkhand_at_90": 76.3,
}

# The same eleven variants, unchanged, run once on the current table (2026-11-12, post hoc). Copied from
# artifacts/awsdata/sensitivity_v2_parser2_status1/sensitivity.json. GAP_SENSITIVITY above is the earlier reader's run.
GAP_SENSITIVITY_CURRENT = {
    "recorded": "2026-11-12",
    "range_low": 7.2,
    "range_high": 24.6,
    "jharkhand_recorded_only": 63.2,
    "jharkhand_at_90": 76.7,
}

# Section-reader fix and one rerun of the four courts (2026-11-06, post hoc). Copied from
# artifacts/awsdata/resections_v2.json and standardized_v2_validated4_parser2_rule{A,B}/standardized.json.
SECTION_FIX = {
    "recorded": "2026-11-06",
    "gap_before": 12.1,
    "gap_after": 10.9,
    "strict_before": 10.0,
    "strict_after": 8.0,
    "main_shift": 1.16,
    "strict_shift": 1.98,
    "line_points": 2.0,
}

# Independent agent review of the two owner sheets (2026-11-03, owner-delegated). Not a human check.
AGENT_REVIEW = {
    "recorded": "2026-11-03",
    "orders_agree": 30,
    "orders_n": 30,
    "jharkhand_early_agree": 10,
    "jharkhand_early_n": 10,
    "mismatch_ok": 13,
    "mismatch_wrong": 16,
    "mismatch_arguable": 19,
    "mismatch_n": 48,
}

# Audit rerun without the 16 labels that review called wrong (2026-11-04, post hoc, frozen config, one run).
# Copied from artifacts/phase3/posthoc_agent_labels.json, posthoc_quality.json and region_tests.csv.
AGENT_LABELS_AUDIT = {
    "recorded": "2026-11-04",
    "excluded": 16,
    "eligible": 1063,
    "robust": 0,
    "punjab_q_main": 0.025,
    "punjab_q_six": 0.011,
    "punjab_q_run": 0.008,
    "maharashtra_q_main": 0.062,
    "maharashtra_q_six": 0.040,
    "maharashtra_q_run": 0.048,
    "q_threshold": 0.05,
}

# All eight courts that passed the model reading of the labels (2026-10-28, post hoc). The gap is not comparable:
# the share of orders with a recorded outcome ranges from 14% to 83% across the courts.
EIGHT_COURTS = {
    "recorded": "2026-10-28",
    "adjusted_low": 0.576,
    "adjusted_high": 0.881,
    "spread_points": 30.5,
    "spread_low": 28.4,
    "spread_high": 32.6,
    "year_spread_low": 24.7,
    "year_spread_high": 40.6,
    "labelled_low": 0.136,
    "labelled_high": 0.826,
}

# Eight courts on the current tables (2026-11-12, post hoc, diagnostic only: still not comparable). Copied from
# artifacts/awsdata/standardized_v2_validated8_parser2_status1_ruleB/standardized.json. EIGHT_COURTS above is the earlier reader's run.
EIGHT_COURTS_CURRENT = {
    "recorded": "2026-11-12",
    "adjusted_low": 0.579,
    "adjusted_high": 0.877,
    "spread_points": 29.9,
    "spread_low": 27.9,
    "spread_high": 31.9,
    "year_spread_low": 24.2,
    "year_spread_high": 39.8,
    "labelled_low": 0.136,
    "labelled_high": 0.826,
}

# Selection check on the orders without a recorded outcome (2026-10-28/29, post hoc, model-read, crude rates).
# Copied from the larger-data plan, Results.
SELECTION_CHECK = {
    "recorded": "2026-10-29",
    "sampled_orders": 780,
    "second_reader_agree": 155,
    "second_reader_n": 160,
    "spread_recorded_points": 35.4,
    "spread_corrected_points": 28.9,
    "largest_move_points": 25,
    "three_court_move_low": 0.1,
    "three_court_move_high": 1.1,
}

# Factors the audit does not adjust for (from the Phase 3 caveats and the post-hoc checks).
UNADJUSTED_FACTORS = (
    "Narcotics quantity class (small, intermediate or commercial) is not part of the comparison groups.",
    "Custody period before the bail decision is not available in this dataset.",
    "Cases decided from 2024 are charged under the new criminal code (BNS), which the section tables do not map.",
    "Bail1200 is a curated sample of 1,200 judgments, not a random sample of Indian bail decisions.",
)
