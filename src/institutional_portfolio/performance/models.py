"""Typed performance-analysis results."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class PerformanceMetrics:
    """Absolute and benchmark-relative metrics for one explicit sample."""

    observations: int
    first_date: date
    last_date: date
    total_return: float
    annualized_return: float
    annualized_volatility: float
    annualized_excess_return: float
    sharpe_ratio: float | None
    downside_deviation: float
    sortino_ratio: float | None
    benchmark_total_return: float
    benchmark_annualized_return: float
    annualized_active_return: float
    tracking_error: float
    information_ratio: float | None
    beta: float | None
    annualization_factor: int
    reporting_currency: str
