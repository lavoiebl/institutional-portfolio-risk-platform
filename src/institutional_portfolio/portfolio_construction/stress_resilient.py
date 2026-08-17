"""Deterministic defensive-sleeve rule for the stress-resilient portfolio."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from institutional_portfolio.portfolio_construction.models import Allocation

RULE_TOLERANCE = Decimal("0.000001")


@dataclass(frozen=True)
class SleeveRule:
    """One governed sleeve budget and its explicit asset allocations."""

    name: str
    target_weight: Decimal
    allocations: tuple[Allocation, ...]


STRESS_RESILIENT_RULE = (
    SleeveRule(
        "PUBLIC_EQUITY",
        Decimal("0.35"),
        (
            Allocation("XIC", Decimal("0.12")),
            Allocation("VTI", Decimal("0.13")),
            Allocation("XEF", Decimal("0.10")),
        ),
    ),
    SleeveRule(
        "BONDS",
        Decimal("0.35"),
        (
            Allocation("ZAG", Decimal("0.25")),
            Allocation("BND", Decimal("0.10")),
        ),
    ),
    SleeveRule(
        "REAL_DIVERSIFIERS",
        Decimal("0.20"),
        (
            Allocation("CGL", Decimal("0.15")),
            Allocation("XRE", Decimal("0.05")),
        ),
    ),
    SleeveRule(
        "CASH",
        Decimal("0.10"),
        (Allocation("CBIL", Decimal("0.10")),),
    ),
)


def build_stress_resilient_allocations(
    sleeve_rules: tuple[SleeveRule, ...] = STRESS_RESILIENT_RULE,
) -> tuple[Allocation, ...]:
    """Validate and flatten fixed sleeve budgets without normalization."""
    if not sleeve_rules:
        raise ValueError("At least one defensive sleeve rule is required")
    names = [rule.name for rule in sleeve_rules]
    if any(not name for name in names) or len(names) != len(set(names)):
        raise ValueError("Sleeve rule names must be non-empty and unique")

    allocations: list[Allocation] = []
    for rule in sleeve_rules:
        if rule.target_weight <= 0 or rule.target_weight > 1:
            raise ValueError(f"Invalid target for sleeve {rule.name}")
        if not rule.allocations:
            raise ValueError(f"Sleeve {rule.name} must contain allocations")
        sleeve_total = sum((allocation.weight for allocation in rule.allocations), Decimal("0"))
        if abs(sleeve_total - rule.target_weight) > RULE_TOLERANCE:
            raise ValueError(
                f"Sleeve {rule.name} totals {sleeve_total}; expected {rule.target_weight}"
            )
        for allocation in rule.allocations:
            if not allocation.asset_id or allocation.weight <= 0:
                raise ValueError("Defensive allocations require an asset and positive weight")
        allocations.extend(rule.allocations)

    asset_ids = [allocation.asset_id for allocation in allocations]
    if len(asset_ids) != len(set(asset_ids)):
        raise ValueError("Defensive sleeve rules contain duplicate assets")
    total = sum((allocation.weight for allocation in allocations), Decimal("0"))
    if abs(total - Decimal("1")) > RULE_TOLERANCE:
        raise ValueError(f"Defensive sleeve targets total {total}; expected 1")
    return tuple(allocations)


STRESS_RESILIENT_ALLOCATIONS = build_stress_resilient_allocations()
