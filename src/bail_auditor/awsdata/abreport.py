"""The two A/B comparisons fixed by the 2026-11-03 amendment (Rajasthan), with their display flags.

(i) Bail-type rule: Rajasthan's adjusted rate under rule B (lenient) and rule A (strict). Flagged "sensitive" when the two
differ by more than RULE_FLAG_POINTS. (ii) Court set: the four-court comparison against the five-court comparison; flagged
"changes the other courts" when any of the original courts' adjusted rates moves by more than SET_FLAG_POINTS (the common
groups used change when a court is added). Both are display flags, not bars. Counts and rates only.
"""
RULE_FLAG_POINTS, SET_FLAG_POINTS = 3.0, 1.0
NEW_COURT = "Rajasthan"


def _rates(std: dict) -> dict:
    return {row["court"]: float(row["adjusted_rate"]) for row in std["table"]}


def ab_report(four_rule_b: dict, five_rule_b: dict, five_rule_a: dict) -> dict:
    """Each argument is a parsed standardized.json (four courts rule B; five courts rule B; five courts rule A)."""
    four, five_b, five_a = _rates(four_rule_b), _rates(five_rule_b), _rates(five_rule_a)
    for name, rates in (("five-court rule B", five_b), ("five-court rule A", five_a)):
        if NEW_COURT not in rates:
            raise ValueError(f"{name} result has no {NEW_COURT}")
    for court in four:
        if court not in five_b:
            raise ValueError(f"five-court rule B result is missing {court}")
    rule_gap = abs(five_b[NEW_COURT] - five_a[NEW_COURT]) * 100
    moves = {court: abs(five_b[court] - four[court]) * 100 for court in four}
    return {
        "bail_type_rule": {"rajasthan_rule_b": five_b[NEW_COURT], "rajasthan_rule_a": five_a[NEW_COURT],
                           "difference_points": rule_gap, "sensitive_to_rule": bool(rule_gap > RULE_FLAG_POINTS + 1e-9),
                           "gap_rule_b": float(five_rule_b["spread"]["point"]), "gap_rule_a": float(five_rule_a["spread"]["point"])},
        "court_set": {"courts": {c: {"four": four[c], "five": five_b[c], "change_points": moves[c]} for c in four},
                      "changes_other_courts": bool(any(m > SET_FLAG_POINTS + 1e-9 for m in moves.values())),
                      "gap_four_courts": float(four_rule_b["spread"]["point"]), "gap_five_courts": float(five_rule_b["spread"]["point"])},
    }
