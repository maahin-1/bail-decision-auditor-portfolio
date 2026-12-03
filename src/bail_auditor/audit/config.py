from dataclasses import dataclass


@dataclass(frozen=True)
class AuditConfig:
    """Pre-registered Phase 3 parameters (design spec section 10). Do not change after real results."""

    min_region_cases: int = 20
    min_group_cases: int = 5
    q: float = 0.05
    n_perm: int = 9999
    seed: int = 7
    power_trials: int = 100
    power_n_perm: int = 999
    power_drops: tuple = (0.10, 0.20, 0.30)
    eligible_bail_types: tuple = ("Regular", "Anticipatory")
    eligible_sources: tuple = ("bail1200",)
