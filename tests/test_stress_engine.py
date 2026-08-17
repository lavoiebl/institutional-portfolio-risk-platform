"""Synthetic tests for historical and hypothetical stress calculations."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from institutional_portfolio.stress_testing import (
    StressAssumption,
    StressScenario,
    calculate_historical_asset_impacts,
    calculate_hypothetical_asset_impacts,
    calculate_portfolio_stress,
)


def test_historical_window_uses_close_to_close_intervals() -> None:
    dates = pd.bdate_range("2026-01-01", periods=4)
    returns = pd.DataFrame({"A": [0.50, 0.10, -0.10, 0.20]}, index=dates)
    scenario = StressScenario(
        "H", "Historical", "HISTORICAL", "1", "test", dates[0].date(), dates[3].date(), (), "m"
    )
    impacts = calculate_historical_asset_impacts(returns, scenario)
    assert impacts["A"] == pytest.approx(1.1 * 0.9 * 1.2 - 1)


def test_hypothetical_assumptions_map_by_asset_class() -> None:
    scenario = StressScenario(
        "X",
        "Hypothetical",
        "HYPOTHETICAL",
        "1",
        "test",
        None,
        None,
        (StressAssumption("EQ", -0.2, "test"), StressAssumption("FI", 0.05, "test")),
        "m",
    )
    impacts = calculate_hypothetical_asset_impacts({"A": "EQ", "B": "FI"}, scenario)
    assert impacts == {"A": -0.2, "B": 0.05}


def test_portfolio_stress_contributions_reconcile_and_preserve_zero_weights() -> None:
    rows = calculate_portfolio_stress(
        {"A": 0.6, "B": 0.4, "C": 0.0},
        {"A": -0.2, "B": 0.05, "C": -0.8},
        {
            "A": "HYPOTHETICAL_ASSUMPTION",
            "B": "HYPOTHETICAL_ASSUMPTION",
            "C": "HYPOTHETICAL_ASSUMPTION",
        },
    )
    assert len(rows) == 3
    assert rows[-1].contribution == pytest.approx(0.0)
    assert rows[0].portfolio_impact == pytest.approx(-0.10)
    assert sum(row.contribution for row in rows) == pytest.approx(rows[0].portfolio_impact)


def test_incomplete_hypothetical_assumptions_are_rejected() -> None:
    scenario = StressScenario(
        "X",
        "X",
        "HYPOTHETICAL",
        "1",
        "test",
        None,
        None,
        (StressAssumption("EQ", -0.2, "test"),),
        "m",
    )
    with pytest.raises(ValueError, match="exactly cover"):
        calculate_hypothetical_asset_impacts({"A": "EQ", "B": "FI"}, scenario)


def test_missing_historical_boundary_is_rejected() -> None:
    returns = pd.DataFrame({"A": [0.01, -0.01]}, index=pd.bdate_range("2026-01-02", periods=2))
    scenario = StressScenario(
        "H", "H", "HISTORICAL", "1", "test", date(2026, 1, 1), date(2026, 1, 5), (), "m"
    )
    with pytest.raises(ValueError, match="boundary dates"):
        calculate_historical_asset_impacts(returns, scenario)
