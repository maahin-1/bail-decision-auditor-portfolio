"""Read-only profile of the third-party IBPS dataset copy (Hugging Face: Killer-C0wboy/IBPS-v0.2-dataset).

Writes aggregates only to artifacts/ibps/profile.json (gitignored). It never prints or stores free text
(case_details, reasoning, statute_details, health_condition) or any identifier, and it is not part of the
pre-registered Phase 3 audit.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_IN = ROOT / "data" / "raw" / "ibps" / "full_dataset.json"
DEFAULT_OUT = ROOT / "artifacts" / "ibps" / "profile.json"
CNR = re.compile(r"^([A-Z]{4})(\d{2})(\d{6})(\d{4})$")
COURT_NAMES = {"KLHC": "Kerala", "JHHC": "Jharkhand", "HCBM": "Bombay", "UPHC": "Allahabad", "CGHC": "Chhattisgarh"}
IPC = re.compile(r"\bIPC\b", re.I)
NDPS = re.compile(r"NDPS", re.I)


def pct(part, whole):
    return round(part / whole, 4) if whole else None


def spread(values):
    values = sorted(values)
    if not values:
        return None
    pick = lambda q: values[min(len(values) - 1, int(q * len(values)))]  # noqa: E731
    return {"n": len(values), "min": values[0], "p25": pick(0.25), "median": pick(0.5), "p75": pick(0.75),
            "p99": pick(0.99), "max": values[-1]}


def rate(counter):
    total = sum(counter.values())
    return {"n": total, "granted": counter.get("bail granted", 0),
            "grant_rate": pct(counter.get("bail granted", 0), total)}


def profile(records) -> dict:
    n = len(records)
    keys = sorted({k for r in records for k in r})
    cnr_bad, cnr_seen, dup = 0, set(), 0
    outcomes, bail_types = Counter(), Counter()
    cell = {}      # (court, bail_type) -> outcome counter
    by_year = {}   # court -> year -> outcome counter
    court_year = {}
    missing = Counter()
    ages, custody, n_statutes = [], [], []
    flag_counts = Counter()
    statute_ids = Counter()
    for r in records:
        cnr = str(r.get("CNR", ""))
        m = CNR.match(cnr)
        court = COURT_NAMES.get(m.group(1), m.group(1)) if m else None
        year = int(m.group(4)) if m else None
        cnr_bad += m is None
        dup += cnr in cnr_seen
        cnr_seen.add(cnr)
        outcome, btype = str(r.get("outcome")), str(r.get("bail_type"))
        outcomes[outcome] += 1
        bail_types[btype] += 1
        if court:
            cell.setdefault((court, btype), Counter())[outcome] += 1
            by_year.setdefault(court, {}).setdefault(year, Counter())[outcome] += 1
            court_year[(court, year)] = court_year.get((court, year), 0) + 1
        for field in ("ages", "days_in_custody", "past_criminal_record_charges"):
            missing[field] += r.get(field) is None
        missing["past_criminal_record_exists"] += r.get("past_criminal_record_exists") is None
        missing["health_condition_unknown"] += str(r.get("health_condition", "")).strip().lower().rstrip(".") in (
            "none", "not provided", "")
        if isinstance(r.get("ages"), (int, float)):
            ages.append(r["ages"])
        if isinstance(r.get("days_in_custody"), (int, float)):
            custody.append(r["days_in_custody"])
        statutes = [str(s) for s in (r.get("statutes") or [])]
        n_statutes.append(len(statutes))
        text = " ".join(statutes)
        flag_counts["has_ipc_section"] += bool(IPC.search(text))
        flag_counts["has_ndps_section"] += bool(NDPS.search(text))
        flag_counts["past_record_true"] += r.get("past_criminal_record_exists") is True
        for s in statutes:
            statute_ids[s] += 1
    return {
        "rows": n, "fields": keys, "cnr_unparseable": cnr_bad, "cnr_duplicates": dup,
        "outcomes": rate(outcomes), "bail_types": dict(bail_types),
        "courts": {c: sum(v for (cc, _), v in ((k, sum(o.values())) for k, o in cell.items()) if cc == c)
                   for c in sorted({k[0] for k in cell})},
        "grant_rate_by_court_and_bail_type": {f"{c} | {t}": rate(o) for (c, t), o in sorted(cell.items())},
        "cases_by_court_and_filing_year": {c: {str(y): sum(o.values()) for y, o in sorted(ys.items())}
                                           for c, ys in sorted(by_year.items())},
        "missing_share": {k: pct(v, n) for k, v in missing.items()},
        "flags_share": {k: pct(v, n) for k, v in flag_counts.items()},
        "age": spread(ages), "days_in_custody": spread(custody), "statutes_per_case": spread(n_statutes),
        "top_statutes": statute_ids.most_common(15),
    }


def main(argv=None) -> int:
    src = Path(argv[0]) if argv else DEFAULT_IN
    out = DEFAULT_OUT
    result = profile(json.loads(src.read_text(encoding="utf-8")))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
