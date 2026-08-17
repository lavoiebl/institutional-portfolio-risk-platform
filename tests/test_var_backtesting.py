"""Synthetic tests for rolling historical VaR backtesting."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from institutional_portfolio.risk import backtest_var_forecasts


def _forecasts(dates: pd.DatetimeIndex, var_loss: float = 0.02) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "var_loss": var_loss,
            "expected_shortfall_loss": var_loss + 0.01,
            "confidence_level": 0.95,
            "horizon_days": 1,
        },
        index=dates,
    )


def test_breaches_use_strict_loss_threshold_and_summary_reconciles() -> None:
    dates = pd.bdate_range("2026-01-01", periods=5)
    realized = pd.Series([-0.03, -0.02, -0.01, 0.01, -0.025], index=dates)
    rows, summary = backtest_var_forecasts(_forecasts(dates), realized)
    assert rows["breach_flag"].tolist() == [True, False, False, False, True]
    assert summary.observed_breaches == 2
    assert summary.observed_breach_rate == pytest.approx(0.4)
    assert summary.expected_breaches == pytest.approx(0.25)
    assert summary.average_breach_loss == pytest.approx(0.0275)
    assert summary.maximum_realized_loss == pytest.approx(0.03)
    assert 0 <= summary.kupiec_p_value <= 1


def test_zero_breach_edge_case_has_finite_coverage_statistics() -> None:
    dates = pd.bdate_range("2026-01-01", periods=100)
    _, summary = backtest_var_forecasts(_forecasts(dates), pd.Series(0.001, index=dates))
    assert summary.observed_breaches == 0
    assert summary.average_breach_loss is None
    assert np.isfinite(summary.kupiec_lr_statistic)
    assert np.isfinite(summary.kupiec_p_value)


def test_missing_realized_date_is_rejected() -> None:
    dates = pd.bdate_range("2026-01-01", periods=3)
    with pytest.raises(ValueError, match="Missing realized return"):
        backtest_var_forecasts(_forecasts(dates), pd.Series([0.0, 0.0], index=dates[:2]))


def test_inconsistent_forecast_methodology_is_rejected() -> None:
    dates = pd.bdate_range("2026-01-01", periods=3)
    forecasts = _forecasts(dates)
    forecasts.loc[dates[-1], "confidence_level"] = 0.99
    with pytest.raises(ValueError, match="one valid confidence"):
        backtest_var_forecasts(forecasts, pd.Series(0.0, index=dates))


def test_expected_shortfall_below_var_is_rejected() -> None:
    dates = pd.bdate_range("2026-01-01", periods=3)
    forecasts = _forecasts(dates)
    forecasts["expected_shortfall_loss"] = 0.01
    with pytest.raises(ValueError, match="must not be below"):
        backtest_var_forecasts(forecasts, pd.Series(0.0, index=dates))
