"""Synthetic tests for absolute and benchmark-relative performance analytics."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from institutional_portfolio.performance import (
    build_lagged_risk_free_returns,
    calculate_performance_metrics,
    calculate_portfolio_return_series,
)


def test_constant_weight_returns_reconcile_to_assets_and_benchmark() -> None:
    dates = pd.bdate_range("2026-01-01", periods=3)
    asset_returns = pd.DataFrame({"A": [0.01, 0.02, -0.01], "B": [0.00, 0.01, 0.03]}, index=dates)
    result = calculate_portfolio_return_series(
        asset_returns, {"A": 0.6, "B": 0.4}, {"A": 0.5, "B": 0.5}
    )
    np.testing.assert_allclose(result["portfolio_return"], [0.006, 0.016, 0.006])
    np.testing.assert_allclose(result["benchmark_return"], [0.005, 0.015, 0.01])
    np.testing.assert_allclose(
        result["active_return"],
        result["portfolio_return"] - result["benchmark_return"],
    )


def test_risk_free_alignment_uses_only_rate_known_at_interval_start() -> None:
    dates = pd.DatetimeIndex(["2026-01-05", "2026-01-06", "2026-01-09"])
    rates = pd.DataFrame(
        {
            "rate_date": ["2026-01-02", "2026-01-06"],
            "annualized_rate": [0.0365, 0.99],
        }
    )
    result = build_lagged_risk_free_returns(rates, dates)
    assert result.iloc[0] == pytest.approx(0.0365 / 365)
    assert result.iloc[1] == pytest.approx(0.99 * 3 / 365)


def test_future_reference_rate_does_not_change_prior_intervals() -> None:
    dates = pd.DatetimeIndex(["2026-01-05", "2026-01-06", "2026-01-07"])
    rates = pd.DataFrame(
        {"rate_date": ["2026-01-02", "2026-01-07"], "annualized_rate": [0.04, 0.90]}
    )
    baseline = build_lagged_risk_free_returns(rates, dates)
    changed = rates.copy()
    changed.loc[1, "annualized_rate"] = 0.01
    revised = build_lagged_risk_free_returns(changed, dates)
    np.testing.assert_allclose(baseline, revised)


def test_performance_metrics_reconcile_and_handle_identical_benchmark() -> None:
    dates = pd.bdate_range("2026-01-01", periods=4)
    portfolio = np.array([0.01, -0.005, 0.015, 0.0])
    returns = pd.DataFrame(
        {
            "portfolio_return": portfolio,
            "benchmark_return": portfolio,
            "active_return": np.zeros(4),
        },
        index=dates,
    )
    metrics = calculate_performance_metrics(
        returns, pd.Series(0.0001, index=dates, name="risk_free_return")
    )
    assert metrics.total_return == pytest.approx(np.prod(1 + portfolio) - 1)
    assert metrics.benchmark_total_return == pytest.approx(metrics.total_return)
    assert metrics.annualized_active_return == pytest.approx(0.0)
    assert metrics.tracking_error == pytest.approx(0.0)
    assert metrics.information_ratio is None
    assert metrics.beta == pytest.approx(1.0)
    assert metrics.reporting_currency == "CAD"


def test_beta_uses_covariance_relative_to_benchmark() -> None:
    dates = pd.bdate_range("2026-01-01", periods=5)
    benchmark = np.array([-0.02, -0.01, 0.0, 0.01, 0.02])
    portfolio = 2 * benchmark + 0.001
    returns = pd.DataFrame(
        {
            "portfolio_return": portfolio,
            "benchmark_return": benchmark,
            "active_return": portfolio - benchmark,
        },
        index=dates,
    )
    metrics = calculate_performance_metrics(
        returns, pd.Series(0.0, index=dates, name="risk_free_return")
    )
    assert metrics.beta == pytest.approx(2.0)


@pytest.mark.parametrize(
    ("weights", "message"),
    [
        ({"A": 1.0}, "exactly cover"),
        ({"A": 0.8, "B": 0.3}, "sum to one"),
        ({"A": -0.1, "B": 1.1}, "within.*0, 1"),
    ],
)
def test_invalid_weights_are_rejected(weights: dict[str, float], message: str) -> None:
    returns = pd.DataFrame(
        {"A": [0.01, 0.02], "B": [0.0, 0.01]},
        index=pd.bdate_range("2026-01-01", periods=2),
    )
    with pytest.raises(ValueError, match=message):
        calculate_portfolio_return_series(returns, weights, {"A": 0.5, "B": 0.5})


def test_metric_dates_must_match_risk_free_series_exactly() -> None:
    dates = pd.bdate_range("2026-01-01", periods=3)
    returns = pd.DataFrame(
        {
            "portfolio_return": [0.01, 0.02, 0.01],
            "benchmark_return": [0.01, 0.01, 0.01],
            "active_return": [0.0, 0.01, 0.0],
        },
        index=dates,
    )
    with pytest.raises(ValueError, match="identical dates"):
        calculate_performance_metrics(
            returns, pd.Series(0.0, index=dates[1:], name="risk_free_return")
        )
