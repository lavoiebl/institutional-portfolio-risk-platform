"""Synthetic tests for drawdown, tail-risk, and rolling-risk analytics."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from institutional_portfolio.risk import (
    calculate_drawdown_path,
    calculate_historical_var_es,
    calculate_rolling_historical_var_es,
    calculate_rolling_risk_metrics,
)


def test_drawdown_path_reconciles_peaks_and_recovery_dates() -> None:
    dates = pd.bdate_range("2026-01-01", periods=4)
    returns = pd.Series([0.10, -0.10, -0.05, 0.20], index=dates)

    result = calculate_drawdown_path(returns)

    expected_wealth = np.cumprod(1 + returns.to_numpy())
    np.testing.assert_allclose(result["wealth_index"], expected_wealth)
    np.testing.assert_allclose(result["running_peak"], [1.10, 1.10, 1.10, expected_wealth[-1]])
    np.testing.assert_allclose(result["drawdown"], expected_wealth / result["running_peak"] - 1)
    assert result.loc[dates[1], "peak_date"] == dates[0]
    assert result.loc[dates[1], "recovery_date"] == dates[3]
    assert result.loc[dates[2], "recovery_date"] == dates[3]
    assert pd.isna(result.loc[dates[3], "recovery_date"])


def test_drawdown_path_marks_unrecovered_losses() -> None:
    dates = pd.bdate_range("2026-01-01", periods=3)
    result = calculate_drawdown_path(pd.Series([0.02, -0.01, -0.02], index=dates))
    assert pd.isna(result.loc[dates[-1], "recovery_date"])
    assert result.loc[dates[-1], "drawdown"] < 0


def test_historical_var_and_expected_shortfall_are_positive_loss_magnitudes() -> None:
    returns = pd.Series(
        [-0.05, -0.04, 0.00, 0.01, 0.02],
        index=pd.bdate_range("2026-01-01", periods=5),
    )
    estimate = calculate_historical_var_es(returns, confidence_level=0.80)
    assert estimate.var_loss == pytest.approx(0.042)
    assert estimate.expected_shortfall_loss == pytest.approx(0.05)
    assert estimate.expected_shortfall_loss >= estimate.var_loss
    assert estimate.horizon_days == 1


def test_var_forecast_excludes_same_day_and_future_returns() -> None:
    dates = pd.bdate_range("2026-01-01", periods=8)
    returns = pd.Series([-0.03, -0.02, 0.01, 0.02, 0.00, -0.01, 0.03, 0.01], index=dates)
    baseline = calculate_rolling_historical_var_es(returns, lookback_days=5)
    revised_returns = returns.copy()
    revised_returns.iloc[5:] = [-0.90, -0.80, -0.70]
    revised = calculate_rolling_historical_var_es(revised_returns, lookback_days=5)
    assert revised.loc[dates[5], "var_loss"] == pytest.approx(baseline.loc[dates[5], "var_loss"])
    assert revised.loc[dates[5], "expected_shortfall_loss"] == pytest.approx(
        baseline.loc[dates[5], "expected_shortfall_loss"]
    )


def test_rolling_metrics_use_exact_trailing_windows_and_reconcile_beta() -> None:
    dates = pd.bdate_range("2026-01-01", periods=5)
    benchmark = np.array([-0.02, -0.01, 0.00, 0.01, 0.02])
    portfolio = 2 * benchmark
    returns = pd.DataFrame(
        {
            "portfolio_return": portfolio,
            "benchmark_return": benchmark,
            "active_return": portfolio - benchmark,
        },
        index=dates,
    )
    result = calculate_rolling_risk_metrics(returns, windows=(3,), annualization_factor=252)
    last = result[result["metric_date"] == dates[-1]].set_index("metric_name")
    assert len(result) == 12
    assert last.loc["BETA", "metric_value"] == pytest.approx(2.0)
    expected_volatility = np.std(portfolio[-3:], ddof=1) * np.sqrt(252)
    assert last.loc["ANNUALIZED_VOLATILITY", "metric_value"] == pytest.approx(expected_volatility)
    assert set(result["window_days"]) == {3}


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ([0.01, np.nan], "finite"),
        ([0.01, -1.0], "greater than -1"),
    ],
)
def test_invalid_return_values_are_rejected(values: list[float], message: str) -> None:
    returns = pd.Series(values, index=pd.bdate_range("2026-01-01", periods=2))
    with pytest.raises(ValueError, match=message):
        calculate_drawdown_path(returns)


def test_invalid_tail_risk_and_window_parameters_are_rejected() -> None:
    dates = pd.bdate_range("2026-01-01", periods=3)
    returns = pd.Series([0.01, -0.01, 0.0], index=dates)
    with pytest.raises(ValueError, match="strictly between"):
        calculate_historical_var_es(returns, confidence_level=1.0)
    with pytest.raises(ValueError, match="one-day horizon"):
        calculate_historical_var_es(returns, horizon_days=10)
    frame = pd.DataFrame(
        {"portfolio_return": returns, "benchmark_return": returns, "active_return": 0.0}
    )
    with pytest.raises(ValueError, match="at least two"):
        calculate_rolling_risk_metrics(frame, windows=(1,))
