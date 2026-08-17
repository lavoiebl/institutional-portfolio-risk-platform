"""Deterministic tests for the defensive stress-resilient sleeve rule."""

from dataclasses import replace
from decimal import Decimal

import pytest

from institutional_portfolio.portfolio_construction.models import Allocation
from institutional_portfolio.portfolio_construction.stress_resilient import (
    STRESS_RESILIENT_ALLOCATIONS,
    STRESS_RESILIENT_RULE,
    build_stress_resilient_allocations,
)


def test_canonical_rule_reconciles_sleeves_and_total() -> None:
    weights = {
        allocation.asset_id: allocation.weight for allocation in STRESS_RESILIENT_ALLOCATIONS
    }
    assert weights == {
        "XIC": Decimal("0.12"),
        "VTI": Decimal("0.13"),
        "XEF": Decimal("0.10"),
        "ZAG": Decimal("0.25"),
        "BND": Decimal("0.10"),
        "CGL": Decimal("0.15"),
        "XRE": Decimal("0.05"),
        "CBIL": Decimal("0.10"),
    }
    assert sum(weights.values()) == Decimal("1.00")
    assert sum(weights[asset] for asset in ("XIC", "VTI", "XEF")) == Decimal("0.35")
    assert sum(weights[asset] for asset in ("ZAG", "BND")) == Decimal("0.35")
    assert sum(weights[asset] for asset in ("CGL", "XRE")) == Decimal("0.20")


def test_rule_rejects_sleeve_total_mismatch_without_normalization() -> None:
    invalid_equity = replace(
        STRESS_RESILIENT_RULE[0],
        allocations=(Allocation("XIC", Decimal("0.01")),)
        + STRESS_RESILIENT_RULE[0].allocations[1:],
    )
    with pytest.raises(ValueError, match="PUBLIC_EQUITY totals"):
        build_stress_resilient_allocations((invalid_equity,) + STRESS_RESILIENT_RULE[1:])


def test_rule_rejects_duplicate_assets_across_sleeves() -> None:
    duplicate_cash = replace(
        STRESS_RESILIENT_RULE[-1],
        allocations=(Allocation("XIC", Decimal("0.10")),),
    )
    with pytest.raises(ValueError, match="duplicate assets"):
        build_stress_resilient_allocations(STRESS_RESILIENT_RULE[:-1] + (duplicate_cash,))
