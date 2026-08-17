"""Validated drawdown, historical tail-risk, and rolling-risk calculations."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

from institutional_portfolio.portfolio_construction.optimization import (
    TRADING_DAYS_PER_YEAR,
)
from institutional_portfolio.risk.models import TailRiskEstimate

ZERO_TOLERANCE = 1e-12
DEFAULT_CONFIDENCE_LEVEL = 0.95
DEFAULT_VAR_LOOKBACK_DAYS = 252
DEFAULT_ROLLING_WINDOWS = (63, 252)


def calculate_drawdown_path(portfolio_returns: pd.Series) -> pd.DataFrame:
    """Calculate wealth, running peaks, drawdowns, and eventual recovery dates."""
    returns = _validated_return_series(portfolio_returns)
    dates = returns.index
    wealth = np.cumprod(1.0 + returns.to_numpy(dtype=float))

    # Initial capital of 1.0 precedes the first stored return. The first return date is the
    # auditable in-sample proxy for that pre-sample peak when the first return is negative.
    running_peak = np.maximum.accumulate(np.maximum(wealth, 1.0))
    drawdown = np.minimum(wealth / running_peak - 1.0, 0.0)
    peak_dates: list[pd.Timestamp] = []
    peak_date = dates[0]
    previous_peak = 1.0
    for position, current_wealth in enumerate(wealth):
        if current_wealth >= previous_peak:
            peak_date = dates[position]
            previous_peak = current_wealth
        peak_dates.append(peak_date)

    recovery_dates: list[pd.Timestamp | None] = []
    for position, current_drawdown in enumerate(drawdown):
        if current_drawdown >= -ZERO_TOLERANCE:
            recovery_dates.append(None)
            continue
        future = np.flatnonzero(wealth[position + 1 :] >= running_peak[position])
        recovery_dates.append(dates[position + 1 + future[0]] if future.size else None)

    result = pd.DataFrame(
        {
            "wealth_index": wealth,
            "running_peak": running_peak,
            "drawdown": drawdown,
            "peak_date": pd.DatetimeIndex(peak_dates),
            "recovery_date": np.array(recovery_dates, dtype="datetime64[ns]"),
        },
        index=dates.copy(),
    )
    result.index.name = "drawdown_date"
    return result


def calculate_historical_var_es(
    returns: pd.Series,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
    horizon_days: int = 1,
) -> TailRiskEstimate:
    """Estimate positive historical VaR and expected-shortfall loss magnitudes."""
    validated = _validated_return_series(returns)
    _validate_tail_risk_parameters(confidence_level, horizon_days)
    values = validated.to_numpy(dtype=float)
    threshold = float(np.quantile(values, 1.0 - confidence_level, method="linear"))
    tail = values[values <= threshold]
    return TailRiskEstimate(
        observations=len(values),
        confidence_level=confidence_level,
        horizon_days=horizon_days,
        var_loss=max(0.0, -threshold),
        expected_shortfall_loss=max(0.0, -float(np.mean(tail))),
    )


def calculate_rolling_historical_var_es(
    returns: pd.Series,
    lookback_days: int = DEFAULT_VAR_LOOKBACK_DAYS,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
    horizon_days: int = 1,
) -> pd.DataFrame:
    """Forecast tail risk using only observations strictly before each forecast date."""
    validated = _validated_return_series(returns)
    _validate_tail_risk_parameters(confidence_level, horizon_days)
    if lookback_days < 2:
        raise ValueError("lookback_days must be at least two")
    if len(validated) <= lookback_days:
        raise ValueError("Returns must contain more observations than lookback_days")

    records: list[dict[str, object]] = []
    values = validated.to_numpy(dtype=float)
    for position in range(lookback_days, len(validated)):
        sample = values[position - lookback_days : position]
        threshold = float(np.quantile(sample, 1.0 - confidence_level, method="linear"))
        tail = sample[sample <= threshold]
        records.append(
            {
                "forecast_date": validated.index[position],
                "lookback_days": lookback_days,
                "confidence_level": confidence_level,
                "horizon_days": horizon_days,
                "var_loss": max(0.0, -threshold),
                "expected_shortfall_loss": max(0.0, -float(np.mean(tail))),
            }
        )
    return pd.DataFrame.from_records(records).set_index("forecast_date")


def calculate_rolling_risk_metrics(
    returns: pd.DataFrame,
    windows: Iterable[int] = DEFAULT_ROLLING_WINDOWS,
    annualization_factor: int = TRADING_DAYS_PER_YEAR,
) -> pd.DataFrame:
    """Calculate trailing annualized risk metrics on inclusive monitoring windows."""
    required = ("portfolio_return", "benchmark_return", "active_return")
    missing = set(required) - set(returns.columns)
    if missing:
        raise ValueError(f"Risk returns are missing columns: {sorted(missing)}")
    validated = _validated_return_frame(returns.loc[:, list(required)])
    if annualization_factor <= 0:
        raise ValueError("annualization_factor must be positive")
    window_values = tuple(windows)
    if not window_values or any(window < 2 for window in window_values):
        raise ValueError("Rolling windows must contain integers of at least two")
    if len(set(window_values)) != len(window_values):
        raise ValueError("Rolling windows must be unique")

    records: list[dict[str, object]] = []
    scale = float(np.sqrt(annualization_factor))
    portfolio = validated["portfolio_return"]
    benchmark = validated["benchmark_return"]
    active = validated["active_return"]
    for window in window_values:
        if len(validated) < window:
            continue
        benchmark_variance = benchmark.rolling(window, min_periods=window).var(ddof=1)
        metric_series = (
            (
                "ANNUALIZED_VOLATILITY",
                portfolio.rolling(window, min_periods=window).std(ddof=1) * scale,
                "DECIMAL",
            ),
            (
                "ANNUALIZED_DOWNSIDE_DEVIATION",
                portfolio.clip(upper=0.0).pow(2).rolling(window, min_periods=window).mean().pow(0.5)
                * scale,
                "DECIMAL",
            ),
            (
                "ANNUALIZED_TRACKING_ERROR",
                active.rolling(window, min_periods=window).std(ddof=1) * scale,
                "DECIMAL",
            ),
            (
                "BETA",
                portfolio.rolling(window, min_periods=window).cov(benchmark)
                / benchmark_variance.where(benchmark_variance > ZERO_TOLERANCE),
                "RATIO",
            ),
        )
        for metric_name, values, metric_unit in metric_series:
            populated = values.dropna()
            metric_dates = pd.DatetimeIndex(populated.index)
            for position, metric_value in enumerate(populated.to_numpy(dtype=float)):
                records.append(
                    _rolling_record(
                        metric_dates[position],
                        window,
                        metric_name,
                        float(metric_value),
                        metric_unit,
                    )
                )
    result = pd.DataFrame.from_records(records)
    if result.empty:
        return pd.DataFrame(
            columns=["metric_date", "window_days", "metric_name", "metric_value", "metric_unit"]
        )
    return result.sort_values(
        ["metric_date", "window_days", "metric_name"], kind="stable"
    ).reset_index(drop=True)


def _rolling_record(
    metric_date: pd.Timestamp,
    window_days: int,
    metric_name: str,
    metric_value: float,
    metric_unit: str,
) -> dict[str, object]:
    return {
        "metric_date": metric_date,
        "window_days": window_days,
        "metric_name": metric_name,
        "metric_value": metric_value,
        "metric_unit": metric_unit,
    }


def _validated_return_series(returns: pd.Series) -> pd.Series:
    if not isinstance(returns, pd.Series):
        raise ValueError("Returns must be a pandas Series")
    frame = _validated_return_frame(returns.rename("return").to_frame())
    return pd.Series(frame["return"], index=frame.index, dtype=float, name="return")


def _validated_return_frame(returns: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(returns.index, pd.DatetimeIndex):
        raise ValueError("Returns must use a DatetimeIndex")
    if returns.index.has_duplicates or not returns.index.is_monotonic_increasing:
        raise ValueError("Return dates must be sorted and unique")
    if returns.empty or returns.columns.duplicated().any():
        raise ValueError("Returns must have non-empty unique columns")
    numeric = pd.DataFrame(
        returns.to_numpy(dtype=float),
        index=returns.index.copy(),
        columns=returns.columns.copy(),
    )
    values = numeric.to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Returns must be finite and non-null")
    if np.any(values <= -1):
        raise ValueError("Returns must be greater than -1")
    return numeric


def _validate_tail_risk_parameters(confidence_level: float, horizon_days: int) -> None:
    if not 0.0 < confidence_level < 1.0:
        raise ValueError("confidence_level must be strictly between zero and one")
    if horizon_days != 1:
        raise ValueError("The baseline historical model supports only a one-day horizon")
