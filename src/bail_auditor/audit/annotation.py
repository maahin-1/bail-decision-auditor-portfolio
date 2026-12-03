import re

import numpy as np
import pandas as pd

from .ipc import ipc_bases, substantive

# Frozen before any outcome analysis; the owner reviews this table before the real run. Ranges are
# inclusive on the integer part of the section number (so 354A..354D all match (354, 354)).
CROSSWALK = {
    "Murder": {"ranges": [(299, 303)], "sections": ["304"], "keywords": []},
    "Attempt to Murder": {"ranges": [(307, 308)], "sections": [], "keywords": []},
    "Dowry Harassment": {"ranges": [], "sections": ["304B", "498A"], "keywords": ["dowry"]},
    "Domestic Violence": {"ranges": [], "sections": ["498A", "304B", "323", "324", "325", "326", "506", "354"],
                          "keywords": ["domestic violence"]},
    "Sexual Offense": {"ranges": [(354, 354), (375, 377)], "sections": ["509"],
                       "keywords": ["pocso", "protection of children"]},
    "Fraud or Cheating": {"ranges": [(405, 409), (415, 424), (463, 477)], "sections": [], "keywords": []},
    "Theft or Robbery": {"ranges": [(378, 382), (390, 402), (410, 414)], "sections": [], "keywords": []},
    "Kidnapping": {"ranges": [(359, 373)], "sections": [], "keywords": []},
    "Extortion": {"ranges": [(383, 389), (503, 506)], "sections": [], "keywords": []},
    "Cyber Crime": {"ranges": [(463, 477)], "sections": ["419", "420", "500", "509", "354D"],
                    "keywords": ["information technology", "it act"]},
    # NDPS is not IPC, so the structured fields are empty for Narcotics: validate against the facts text
    # (known before the decision; the judge's reasoning is never used).
    "Narcotics": {"ranges": [], "sections": [], "keywords": ["ndps", "narcotic"],
                  "text_keywords": ["ndps", "narcotic", "psychotropic", "contraband", "ganja", "cannabis", "charas",
                                    "hashish", "heroin", "smack", "brown sugar", "opium", "poppy", "doda", "mdma",
                                    "ecstasy", "lsd", "methamphetamine", "mephedrone", "ketamine", "cocaine",
                                    "codeine", "tramadol", "alprazolam", "ephedrine"]},
}


def section_matches(base, rule) -> bool:
    if base in rule["sections"]:
        return True
    number = int(re.match(r"\d+", base).group())
    return any(lo <= number <= hi for lo, hi in rule["ranges"])


def _has_special_laws(text) -> bool:
    return isinstance(text, str) and text.strip() not in ("", "[]")


def check_annotations(df):
    rows, mismatch_rows = [], []
    for crime, rule in CROSSWALK.items():
        part = df[df["crime_type"] == crime]
        checkable = consistent = 0
        for _, r in part.iterrows():
            bases = substantive(ipc_bases(r["offense_sections"]))
            laws = r["special_laws"] if _has_special_laws(r["special_laws"]) else ""
            text_keywords = rule.get("text_keywords", [])
            facts = str(r["fact_summary"]).lower() if text_keywords and isinstance(r.get("fact_summary"), str) else ""
            if not bases and not laws and not facts.strip():
                continue
            checkable += 1
            ok = (any(section_matches(b, rule) for b in bases) or any(k in laws.lower() for k in rule["keywords"])
                  or any(k in facts for k in text_keywords))
            consistent += ok
            if not ok:
                mismatch_rows.append({
                    "case_id": r["case_id"], "crime_type": crime, "region": r["region"], "court": r["court"],
                    "ipc_sections_checked": ";".join(bases), "special_laws": laws,
                })
        if len(part):
            rows.append({"crime_type": crime, "n": len(part), "checkable": checkable, "consistent": consistent,
                         "share_consistent": consistent / checkable if checkable else np.nan})
    summary = pd.DataFrame(rows, columns=["crime_type", "n", "checkable", "consistent", "share_consistent"])
    mismatches = pd.DataFrame(mismatch_rows, columns=["case_id", "crime_type", "region", "court",
                                                      "ipc_sections_checked", "special_laws"])
    mismatches = mismatches.sort_values("case_id", kind="stable").reset_index(drop=True)
    return summary, mismatches
