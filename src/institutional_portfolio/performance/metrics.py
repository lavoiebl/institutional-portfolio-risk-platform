"""Validated constant-weight performance and relative-return calculations."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import pandas as pd

from institutional_portfolio.performance.models import PerformanceMetrics
from institutional_portfolio.portfolio_construction.optimization import (
    TRADING_DAYS_PER_YEAR,
)

WEIGHT_TOLERANCE = 0.000001
ZERO_TOLERANCE = 1e-12


def calculate_portfolio_return_series(
    asset_returns: pd.DataFrame,
    portfolio_weights: Mapping[str, float],
    benchmark_weights: Mapping[str, float],
) -> pd.DataFrame:
    """Calculate hypothetical daily constant-weight portfolio and benchmark returns."""
    _validate_return_matrix(asset_returns)
    asset_ids = [str(column) for column in asset_returns.columns]
    portfolio_vector = _validated_weight_vector(asset_ids, portfolio_weights, "portfolio")
    benchmark_vector = _validated_weight_vector(asset_ids, benchmark_weights, "benchmark")
    values = asset_returns.to_numpy(dtype=float)
    portfolio_returns = values @ portfolio_vector
    benchmark_returns = values @ benchmark_vector
    result = pd.DataFrame(
        {
            "portfolio_return": portfolio_returns,
            "benchmark_return": benchmark_returns,
            "active_return": portfolio_returns - benchmark_returns,
        },
        index=asset_returns.index.copy(),
    )
    result.index.name = "return_date"
    return result


def build_lagged_risk_free_returns(
    reference_rates: pd.DataFrame,
    return_dates: pd.DatetimeIndex,
    maximum_rate_age_days: int = 14,
) -> pd.Series:
    """Accrue a lagged annualized reference rate over each return-date interval."""
    if maximum_rate_age_days <= 0:
        raise ValueError("maximum_rate_age_days must be positive")
    if len(return_dates) < 2:
        raise ValueError("At least two return dates are required")
    if return_dates.has_duplicates or not return_dates.is_monotonic_increasing:
        raise ValueError("Return dates must be sorted and unique")
    required = {"rate_date", "annualized_rate"}
    missing = required - set(reference_rates.columns)
    if missing:
        raise ValueError(f"Reference rates are missing columns: {sorted(missing)}")

    rates = reference_rates.loc[:, ["rate_date", "annualized_rate"]].copy()
    rates["rate_date"] = pd.to_datetime(rates["rate_date"], errors="raise")
    rates["annualized_rate"] = pd.to_numeric(rates["annualized_rate"], errors="raise")
    if rates["rate_date"].duplicated().any():
        raise ValueError("Reference rates contain duplicate dates")
    if (
        rates["annualized_rate"].isna().any()
        or not np.isfinite(rates["annualized_rate"].to_numpy(dtype=float)).all()
    ):
        raise ValueError("Reference rates must be finite and non-null")
    if (rates["annualized_rate"] <= -1).any():
        raise ValueError("Reference rates must be greater than -1")
    rates = rates.sort_values("rate_date", kind="stable")

    intervals = pd.DataFrame(
        {
            "return_date": return_dates[1:],
            "accrual_start": return_dates[:-1],
        }
    )
    aligned = pd.merge_asof(
        intervals.sort_values("accrual_start"),
        rates.rename(columns={"rate_date": "published_date"}),
        left_on="accrual_start",
        right_on="published_date",
        direction="backward",
        tolerance=pd.Timedelta(days=maximum_rate_age_days),
    )
    if aligned["annualized_rate"].isna().any():
        missing_start = aligned.loc[aligned["annualized_rate"].isna(), "accrual_start"].iloc[0]
        raise ValueError(f"No prior risk-free rate within tolerance of {missing_start.date()}")
    day_count = (aligned["return_date"] - aligned["accrual_start"]).dt.days
    values = aligned["annualized_rate"] * day_count / 365.0
    return pd.Series(
        values.to_numpy(dtype=float),
        index=pd.DatetimeIndex(aligned["return_date"]),
        name="risk_free_return",
    )


def calculate_performance_metrics(
    returns: pd.DataFrame,
    risk_free_returns: pd.Series,
    annualization_factor: int = TRADING_DAYS_PER_YEAR,
    reporting_currency: str = "CAD",
) -> PerformanceMetrics:
    """Calculate absolute and benchmark-relative metrics on exactly aligned dates."""
    required = {"portfolio_return", "benchmark_return", "active_return"}
    missing = required - set(returns.columns)
    if missing:
        raise ValueError(f"Performance returns are missing columns: {sorted(missing)}")
    _validate_return_matrix(returns.loc[:, sorted(required)])
    if annualization_factor <= 0:
        raise ValueError("annualization_factor must be positive")
    if reporting_currency != "CAD":
        raise ValueError("Performance metrics must use CAD reporting currency")
    if not isinstance(risk_free_returns.index, pd.DatetimeIndex):
        raise ValueError("Risk-free returns must use a DatetimeIndex")
    if not returns.index.equals(risk_free_returns.index):
        raise ValueError("Performance and risk-free returns must have identical dates")
    risk_free = risk_free_returns.to_numpy(dtype=float)
    if not np.isfinite(risk_free).all() or np.any(risk_free <= -1):
        raise ValueError("Risk-free returns must be finite and greater than -1")
    if len(returns) < 2:
        raise ValueError("At least two aligned observations are required")

    portfolio = returns["portfolio_return"].to_numpy(dtype=float)
    benchmark = returns["benchmark_return"].to_numpy(dtype=float)
    active = returns["active_return"].to_numpy(dtype=float)
    excess = portfolio - risk_free
    observations = len(returns)

    total_return = float(np.prod(1 + portfolio) - 1)
    benchmark_total = float(np.prod(1 + benchmark) - 1)
    annualized_return = _geometric_annualization(total_return, observations, annualization_factor)
    benchmark_annualized = _geometric_annualization(
        benchmark_total, observations, annualization_factor
    )
    annualized_volatility = float(np.std(portfolio, ddof=1) * np.sqrt(annualization_factor))
    excess_volatility = float(np.std(excess, ddof=1) * np.sqrt(annualization_factor))
    annualized_excess = float(np.mean(excess) * annualization_factor)
    downside = np.minimum(excess, 0.0)
    downside_deviation = float(
        np.sqrt(np.mean(np.square(downside))) * np.sqrt(annualization_factor)
    )
    tracking_error = float(np.std(active, ddof=1) * np.sqrt(annualization_factor))
    annualized_active = float(np.mean(active) * annualization_factor)
    benchmark_variance = float(np.var(benchmark, ddof=1))
    beta = (
        float(np.cov(portfolio, benchmark, ddof=1)[0, 1] / benchmark_variance)
        if benchmark_variance > ZERO_TOLERANCE
        else None
    )

    return PerformanceMetrics(
        observations=observations,
        first_date=returns.index[0].date(),
        last_date=returns.index[-1].date(),
        total_return=total_return,
        annualized_return=annualized_return,
        annualized_volatility=annualized_volatility,
        annualized_excess_return=annualized_excess,
        sharpe_ratio=(
            annualized_excess / excess_volatility if excess_volatility > ZERO_TOLERANCE else None
        ),
        downside_deviation=downside_deviation,
        sortino_ratio=(
            annualized_excess / downside_deviation if downside_deviation > ZERO_TOLERANCE else None
        ),
        benchmark_total_return=benchmark_total,
        benchmark_annualized_return=benchmark_annualized,
        annualized_active_return=annualized_active,
        tracking_error=tracking_error,
        information_ratio=(
            annualized_active / tracking_error if tracking_error > ZERO_TOLERANCE else None
        ),
        beta=beta,
        annualization_factor=annualization_factor,
        reporting_currency=reporting_currency,
    )


def _validate_return_matrix(returns: pd.DataFrame) -> None:
    if not isinstance(returns.index, pd.DatetimeIndex):
        raise ValueError("Returns must use a DatetimeIndex")
    if returns.index.has_duplicates or not returns.index.is_monotonic_increasing:
        raise ValueError("Return dates must be sorted and unique")
    if returns.columns.duplicated().any() or returns.empty:
        raise ValueError("Returns must have non-empty unique columns")
    values = returns.apply(pd.to_numeric, errors="raise").to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Returns must be finite and non-null")
    if np.any(values <= -1):
        raise ValueError("Returns must be greater than -1")


def _validated_weight_vector(
    columns: list[str], weights: Mapping[str, float], label: str
) -> np.ndarray:
    asset_ids = tuple(columns)
    if set(weights) != set(asset_ids):
        raise ValueError(f"{label.capitalize()} weights must exactly cover return assets")
    vector = np.array([weights[asset_id] for asset_id in asset_ids], dtype=float)
    if not np.isfinite(vector).all() or np.any(vector < 0) or np.any(vector > 1):
        raise ValueError(f"{label.capitalize()} weights must be finite and within [0, 1]")
    if abs(float(vector.sum()) - 1) > WEIGHT_TOLERANCE:
        raise ValueError(f"{label.capitalize()} weights must sum to one")
    return vector


def _geometric_annualization(
    total_return: float, observations: int, annualization_factor: int
) -> float:
    if total_return <= -1:
        return -1.0
    return float((1 + total_return) ** (annualization_factor / observations) - 1)
