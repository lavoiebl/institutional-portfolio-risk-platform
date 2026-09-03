"""Governed generation and persistence of performance analytics."""

from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date
from pathlib import Path
from typing import Literal

import duckdb
import pandas as pd

from institutional_portfolio.data_ingestion.rates import TBILL_SERIES_ID
from institutional_portfolio.database import resolve_database_path
from institutional_portfolio.performance.metrics import (
    build_lagged_risk_free_returns,
    calculate_performance_metrics,
    calculate_portfolio_return_series,
)
from institutional_portfolio.performance.models import PerformanceMetrics
from institutional_portfolio.portfolio_construction.definitions import (
    BENCHMARK_60_40,
    CORE_STATIC_PORTFOLIOS,
    MINIMUM_VOLATILITY_PORTFOLIO_ID,
    RISK_PARITY_PORTFOLIO_ID,
    STRESS_RESILIENT_PORTFOLIO_ID,
)
from institutional_portfolio.portfolio_construction.models import Allocation
from institutional_portfolio.portfolio_construction.returns import (
    SampleMode,
    load_return_matrix,
)

ResultType = Literal[
    "HYPOTHETICAL_STATIC_BACKCAST",
    "IN_SAMPLE_OPTIMIZED_BACKCAST",
    "HYPOTHETICAL_RULE_BACKCAST",
]
REBALANCING_ASSUMPTION = "DAILY_CONSTANT_WEIGHT"
PERFORMANCE_METHODOLOGY_PREFIX = "performance_daily_constant_weight"
PERFORMANCE_METHODOLOGY_VERSION = 2

METRIC_UNITS = {
    "total_return": "DECIMAL_RETURN",
    "annualized_return": "DECIMAL_RETURN",
    "annualized_volatility": "DECIMAL_RETURN",
    "annualized_excess_return": "DECIMAL_RETURN",
    "sharpe_ratio": "RATIO",
    "downside_deviation": "DECIMAL_RETURN",
    "sortino_ratio": "RATIO",
    "benchmark_total_return": "DECIMAL_RETURN",
    "benchmark_annualized_return": "DECIMAL_RETURN",
    "annualized_active_return": "DECIMAL_RETURN",
    "tracking_error": "DECIMAL_RETURN",
    "information_ratio": "RATIO",
    "beta": "RATIO",
}


@dataclass(frozen=True)
class PerformanceLoadSummary:
    """Inserted row counts for one governed performance generation run."""

    portfolio_return_rows_inserted: int
    performance_metric_rows_inserted: int
    portfolios_processed: int
    sample_mode: SampleMode
    methodology_version: str


def performance_methodology_version(sample_mode: SampleMode) -> str:
    """Return the governed performance identity for one source sample."""
    return (
        f"{PERFORMANCE_METHODOLOGY_PREFIX}_{sample_mode.lower()}"
        f"_v{PERFORMANCE_METHODOLOGY_VERSION}"
    )


def generate_performance_analytics(
    database_path: str | Path,
    as_of_date: date,
    sample_mode: SampleMode = "CORE",
) -> PerformanceLoadSummary:
    """Generate and idempotently persist five hypothetical portfolio backcasts."""
    path = resolve_database_path(database_path)
    asset_ids = tuple(allocation.asset_id for allocation in CORE_STATIC_PORTFOLIOS[1].allocations)
    return_matrix = load_return_matrix(path, asset_ids, as_of_date, sample_mode=sample_mode)
    reference_rates = _load_reference_rates(path, as_of_date)
    risk_free = build_lagged_risk_free_returns(
        reference_rates, pd.DatetimeIndex(return_matrix.frame.index)
    )
    aligned_asset_returns = return_matrix.frame.loc[risk_free.index]
    benchmark_weights = _weights_for_assets(BENCHMARK_60_40.allocations, asset_ids)
    methodology_version = performance_methodology_version(sample_mode)
    source_return_methodology_version = return_matrix.methodology_version

    return_rows_inserted = 0
    metric_rows_inserted = 0
    with duckdb.connect(str(path)) as connection:
        connection.execute("BEGIN TRANSACTION")
        try:
            for spec in CORE_STATIC_PORTFOLIOS:
                portfolio_weights = _weights_for_assets(spec.allocations, asset_ids)
                daily = calculate_portfolio_return_series(
                    aligned_asset_returns, portfolio_weights, benchmark_weights
                )
                result_type = _result_type(spec.portfolio_id)
                metrics = calculate_performance_metrics(daily, risk_free)
                return_rows_inserted += _load_daily_returns(
                    connection,
                    spec.portfolio_id,
                    daily,
                    result_type,
                    spec.effective_date,
                    sample_mode,
                    source_return_methodology_version,
                    methodology_version,
                )
                metric_rows_inserted += _load_metrics(
                    connection,
                    spec.portfolio_id,
                    metrics,
                    result_type,
                    spec.effective_date,
                    sample_mode,
                    source_return_methodology_version,
                    methodology_version,
                )
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise

    return PerformanceLoadSummary(
        portfolio_return_rows_inserted=return_rows_inserted,
        performance_metric_rows_inserted=metric_rows_inserted,
        portfolios_processed=len(CORE_STATIC_PORTFOLIOS),
        sample_mode=sample_mode,
        methodology_version=methodology_version,
    )


def _load_reference_rates(path: Path, as_of_date: date) -> pd.DataFrame:
    with duckdb.connect(str(path), read_only=True) as connection:
        frame = connection.execute(
            "SELECT rate_date, annualized_rate FROM reference_rates "
            "WHERE series_id = ? AND rate_date <= ? ORDER BY rate_date",
            [TBILL_SERIES_ID, as_of_date],
        ).fetchdf()
    if frame.empty:
        raise ValueError(f"No governed risk-free rates found for {TBILL_SERIES_ID}")
    return frame


def _weights_for_assets(
    allocations: tuple[Allocation, ...], asset_ids: tuple[str, ...]
) -> dict[str, float]:
    weights = {asset_id: 0.0 for asset_id in asset_ids}
    for allocation in allocations:
        asset_id = allocation.asset_id
        weights[asset_id] = float(allocation.weight)
    return weights


def _result_type(portfolio_id: str) -> ResultType:
    if portfolio_id in {RISK_PARITY_PORTFOLIO_ID, MINIMUM_VOLATILITY_PORTFOLIO_ID}:
        return "IN_SAMPLE_OPTIMIZED_BACKCAST"
    if portfolio_id == STRESS_RESILIENT_PORTFOLIO_ID:
        return "HYPOTHETICAL_RULE_BACKCAST"
    return "HYPOTHETICAL_STATIC_BACKCAST"


def _load_daily_returns(
    connection: duckdb.DuckDBPyConnection,
    portfolio_id: str,
    daily: pd.DataFrame,
    result_type: ResultType,
    weight_as_of_date: date,
    sample_mode: SampleMode,
    source_return_methodology_version: str,
    methodology_version: str,
) -> int:
    existing = {
        str(row[0]): tuple(row[1:])
        for row in connection.execute(
            "SELECT return_date, portfolio_return, benchmark_return, active_return, "
            "reporting_currency, result_type, weight_as_of_date, rebalancing_assumption, "
            "sample_mode, source_return_methodology_version FROM portfolio_returns "
            "WHERE portfolio_id = ? "
            "AND methodology_version = ?",
            [portfolio_id, methodology_version],
        ).fetchall()
    }
    rows_to_insert: list[tuple[object, ...]] = []
    daily_dates = pd.DatetimeIndex(daily.index)
    for position, (_, row) in enumerate(daily.iterrows()):
        return_date = daily_dates[position].date()
        key = str(return_date)
        candidate_numeric = (
            float(row["portfolio_return"]),
            float(row["benchmark_return"]),
            float(row["active_return"]),
        )
        candidate_metadata = (
            "CAD",
            result_type,
            weight_as_of_date,
            REBALANCING_ASSUMPTION,
            sample_mode,
            source_return_methodology_version,
        )
        if key in existing:
            stored = existing[key]
            numeric_matches = all(
                abs(float(stored[index]) - candidate_numeric[index]) <= 1e-10 for index in range(3)
            )
            if not numeric_matches or tuple(stored[3:]) != candidate_metadata:
                raise ValueError(f"Performance return revision conflict for {portfolio_id}/{key}")
            continue
        rows_to_insert.append(
            (
                portfolio_id,
                return_date,
                *candidate_numeric,
                *candidate_metadata,
                methodology_version,
            )
        )
    if rows_to_insert:
        columns = [
            "portfolio_id",
            "return_date",
            "portfolio_return",
            "benchmark_return",
            "active_return",
            "reporting_currency",
            "result_type",
            "weight_as_of_date",
            "rebalancing_assumption",
            "sample_mode",
            "source_return_methodology_version",
            "methodology_version",
        ]
        connection.register(
            "new_performance_returns", pd.DataFrame(rows_to_insert, columns=columns)
        )
        try:
            connection.execute(
                "INSERT INTO portfolio_returns (portfolio_id, return_date, portfolio_return, "
                "benchmark_return, active_return, reporting_currency, result_type, "
                "weight_as_of_date, rebalancing_assumption, sample_mode, "
                "source_return_methodology_version, methodology_version) "
                "SELECT portfolio_id, return_date, portfolio_return, benchmark_return, "
                "active_return, reporting_currency, result_type, weight_as_of_date, "
                "rebalancing_assumption, sample_mode, source_return_methodology_version, "
                "methodology_version "
                "FROM new_performance_returns"
            )
        finally:
            connection.unregister("new_performance_returns")
    return len(rows_to_insert)


def _load_metrics(
    connection: duckdb.DuckDBPyConnection,
    portfolio_id: str,
    metrics: PerformanceMetrics,
    result_type: ResultType,
    weight_as_of_date: date,
    sample_mode: SampleMode,
    source_return_methodology_version: str,
    methodology_version: str,
) -> int:
    metric_values = {
        field.name: getattr(metrics, field.name)
        for field in fields(metrics)
        if field.name in METRIC_UNITS and getattr(metrics, field.name) is not None
    }
    existing = {
        str(row[0]): (float(row[1]), str(row[2]))
        for row in connection.execute(
            "SELECT metric_name, metric_value, source_return_methodology_version "
            "FROM performance_metrics "
            "WHERE portfolio_id = ? AND as_of_date = ? AND sample_mode = ? "
            "AND methodology_version = ?",
            [portfolio_id, metrics.last_date, sample_mode, methodology_version],
        ).fetchall()
    }
    inserted = 0
    for metric_name, metric_value in metric_values.items():
        value = float(metric_value)
        governed_name = metric_name.upper()
        if governed_name in existing:
            stored_value, stored_source_methodology = existing[governed_name]
            if (
                abs(stored_value - value) > 1e-10
                or stored_source_methodology != source_return_methodology_version
            ):
                raise ValueError(
                    f"Performance metric revision conflict for {portfolio_id}/{governed_name}"
                )
            continue
        connection.execute(
            "INSERT INTO performance_metrics (portfolio_id, as_of_date, sample_start_date, "
            "observation_count, sample_mode, result_type, weight_as_of_date, "
            "rebalancing_assumption, metric_name, metric_value, metric_unit, "
            "reporting_currency, annualization_factor, risk_free_series_id, "
            "source_return_methodology_version, methodology_version) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                portfolio_id,
                metrics.last_date,
                metrics.first_date,
                metrics.observations,
                sample_mode,
                result_type,
                weight_as_of_date,
                REBALANCING_ASSUMPTION,
                governed_name,
                value,
                METRIC_UNITS[metric_name],
                metrics.reporting_currency,
                metrics.annualization_factor,
                TBILL_SERIES_ID,
                source_return_methodology_version,
                methodology_version,
            ],
        )
        inserted += 1
    return inserted
