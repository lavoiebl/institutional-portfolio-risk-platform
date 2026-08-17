"""Historical VaR breach classification and unconditional-coverage diagnostics."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import chi2  # type: ignore[import-untyped]

from institutional_portfolio.risk.models import VaRCoverageSummary

COVERAGE_TEST_SIGNIFICANCE = 0.05


def backtest_var_forecasts(
    forecasts: pd.DataFrame,
    realized_returns: pd.Series,
) -> tuple[pd.DataFrame, VaRCoverageSummary]:
    """Match one-day forecasts to realized returns and calculate Kupiec coverage."""
    required = {"var_loss", "expected_shortfall_loss", "confidence_level", "horizon_days"}
    missing = required - set(forecasts.columns)
    if missing:
        raise ValueError(f"VaR forecasts are missing columns: {sorted(missing)}")
    if not isinstance(forecasts.index, pd.DatetimeIndex):
        raise ValueError("VaR forecasts must use a DatetimeIndex")
    if forecasts.empty or forecasts.index.has_duplicates:
        raise ValueError("VaR forecast dates must be non-empty and unique")
    if not forecasts.index.is_monotonic_increasing:
        raise ValueError("VaR forecast dates must be sorted")
    if not isinstance(realized_returns.index, pd.DatetimeIndex):
        raise ValueError("Realized returns must use a DatetimeIndex")
    if realized_returns.index.has_duplicates:
        raise ValueError("Realized return dates must be unique")
    missing_dates = forecasts.index.difference(realized_returns.index)
    if not missing_dates.empty:
        raise ValueError(f"Missing realized return for forecast date {missing_dates[0].date()}")

    numeric = forecasts.loc[:, sorted(required)].to_numpy(dtype=float)
    if not np.isfinite(numeric).all():
        raise ValueError("VaR forecasts must be finite and non-null")
    if (forecasts["var_loss"] < 0).any():
        raise ValueError("VaR loss must be non-negative")
    if (forecasts["expected_shortfall_loss"] < forecasts["var_loss"]).any():
        raise ValueError("Expected shortfall must not be below VaR")
    confidence_values = forecasts["confidence_level"].astype(float).unique()
    horizon_values = forecasts["horizon_days"].astype(int).unique()
    if len(confidence_values) != 1 or not 0 < confidence_values[0] < 1:
        raise ValueError("Forecast series must have one valid confidence level")
    if len(horizon_values) != 1 or horizon_values[0] != 1:
        raise ValueError("Forecast series must have one-day horizon")

    realized = realized_returns.loc[forecasts.index].astype(float)
    if not np.isfinite(realized.to_numpy(dtype=float)).all() or (realized <= -1).any():
        raise ValueError("Realized returns must be finite and greater than -1")
    result = forecasts.copy()
    result["realized_return"] = realized.to_numpy(dtype=float)
    result["realized_loss"] = np.maximum(0.0, -result["realized_return"].to_numpy(dtype=float))
    result["breach_flag"] = result["realized_return"] < -result["var_loss"]

    confidence = float(confidence_values[0])
    breach_probability = 1.0 - confidence
    observations = len(result)
    observed_breaches = int(result["breach_flag"].sum())
    observed_rate = observed_breaches / observations
    lr_statistic = _kupiec_lr(observations, observed_breaches, breach_probability)
    p_value = float(chi2.sf(lr_statistic, df=1))
    breach_losses = result.loc[result["breach_flag"], "realized_loss"]
    summary = VaRCoverageSummary(
        first_forecast_date=result.index[0].date(),
        last_forecast_date=result.index[-1].date(),
        observations=observations,
        confidence_level=confidence,
        horizon_days=int(horizon_values[0]),
        expected_breaches=observations * breach_probability,
        observed_breaches=observed_breaches,
        expected_breach_rate=breach_probability,
        observed_breach_rate=observed_rate,
        kupiec_lr_statistic=lr_statistic,
        kupiec_p_value=p_value,
        coverage_status=(
            "NOT_REJECTED_5_PERCENT"
            if p_value >= COVERAGE_TEST_SIGNIFICANCE
            else "REJECTED_5_PERCENT"
        ),
        average_var_loss=float(result["var_loss"].mean()),
        average_expected_shortfall_loss=float(result["expected_shortfall_loss"].mean()),
        average_breach_loss=(float(breach_losses.mean()) if observed_breaches else None),
        maximum_realized_loss=float(result["realized_loss"].max()),
    )
    result.index.name = "forecast_date"
    return result, summary


def _kupiec_lr(observations: int, breaches: int, expected_probability: float) -> float:
    if observations <= 0 or not 0 <= breaches <= observations:
        raise ValueError("Kupiec inputs require valid observations and breaches")
    if not 0 < expected_probability < 1:
        raise ValueError("Kupiec expected probability must be between zero and one")
    observed_probability = breaches / observations
    null_log_likelihood = breaches * np.log(expected_probability) + (
        observations - breaches
    ) * np.log1p(-expected_probability)
    alternative_log_likelihood = 0.0
    if breaches:
        alternative_log_likelihood += breaches * np.log(observed_probability)
    if breaches < observations:
        alternative_log_likelihood += (observations - breaches) * np.log1p(-observed_probability)
    return max(0.0, float(-2.0 * (null_log_likelihood - alternative_log_likelihood)))
