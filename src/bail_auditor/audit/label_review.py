"""AI-agent label review, 2026-10-12 (an AI agent, the session that orchestrated the pipeline, read crime_type against the facts text
only; the outcome was not shown). This was not a human review and is not human validation of the labels. Recorded as data so the
scorecard and the quality checks can cite it."""

# All 48 crosswalk mismatches, classified.
# The ids are row numbers of the public Bail1200 table. The per-case reasons were left out of this public copy on purpose: they
# described the facts of identifiable matters, and they were one agent's reading, not a validated judgement.
_CROSSWALK_REASON = "the crime-type label does not match the facts text (single-reader judgement, not validated)"
CLEAR_LABEL_ERRORS = {
    case_id: _CROSSWALK_REASON
    for case_id in ("bail1200_457", "bail1200_104", "bail1200_81", "bail1200_90", "bail1200_96", "bail1200_998")
}
ARGUABLE_LABELS = [
    "bail1200_546", "bail1200_94", "bail1200_588", "bail1200_846", "bail1200_787", "bail1200_987",
    "bail1200_988", "bail1200_989", "bail1200_929", "bail1200_961", "bail1200_963", "bail1200_175",
]
MISMATCHES_REVIEWED = 48  # the rest (30) are crosswalk gaps: the label is plausible given the facts

# Owner-delegated agent review of the same 48, 2026-11-03: the cases it marked label_wrong. One Claude agent, not a
# person. Used only for the post-hoc check in quality.run_agent_label_check; no audit label is changed.
AGENT_WRONG_LABELS = (
    "bail1200_81", "bail1200_90", "bail1200_96", "bail1200_104", "bail1200_175", "bail1200_457", "bail1200_546",
    "bail1200_588", "bail1200_846", "bail1200_929", "bail1200_961", "bail1200_963", "bail1200_987", "bail1200_988",
    "bail1200_989", "bail1200_998",
)

# Unbiased check: 60 eligible cases drawn at random (pandas sample, random_state=2026).
RANDOM_SAMPLE = {
    "n": 60, "seed": 2026, "correct": 55, "arguable": 4, "wrong": 1,
    "wrong_ids": ["bail1200_81"],
    "arguable_ids": ["bail1200_880", "bail1200_1135", "bail1200_175", "bail1200_1098"],
    "note": "one sampled record is not a bail decision at all (a different kind of order).",
}
