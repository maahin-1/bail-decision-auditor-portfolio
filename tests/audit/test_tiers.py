import numpy as np

from bail_auditor.audit.ipc import AUXILIARY
from bail_auditor.audit.tiers import SECTION_TIER, TIER_ORDER, case_tier


def test_every_table_entry_uses_a_known_tier_and_no_auxiliary_section():
    assert set(SECTION_TIER.values()) <= set(TIER_ORDER)
    assert not (set(SECTION_TIER) & AUXILIARY)


def test_case_tier_is_the_most_serious_known_substantive_section():
    assert case_tier("302;34") == "life_or_death"
    assert case_tier("323;506") == "under_3y"
    assert case_tier("323;420") == "3_to_7y"
    assert case_tier("420;366") == "over_7y"


def test_case_tier_none_when_nothing_known():
    assert case_tier("34;120B") is None
    assert case_tier("") is None
    assert case_tier(np.nan) is None
    assert case_tier("499") is None  # not in the table


def test_review_additions_and_the_457_move():
    expected = {
        "385": "under_3y", "170": "under_3y", "294B": "under_3y",
        "414": "3_to_7y", "368": "3_to_7y", "402": "3_to_7y", "457": "3_to_7y", "489C": "3_to_7y",
        "399": "over_7y", "333": "over_7y", "328": "over_7y", "473": "over_7y",
        "311": "life_or_death",
    }
    for section, tier in expected.items():
        assert SECTION_TIER[section] == tier, section
