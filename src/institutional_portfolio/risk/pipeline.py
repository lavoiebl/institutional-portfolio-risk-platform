"""Governed generation and persistence of risk analytics."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from institutional_portfolio.database import resolve_database_path
from institutional_portfolio.performance.pipeline import PERFORMANCE_METHODOLOGY_PREFIX
from institutional_portfolio.portfolio_construction.optimization import TRADING_DAYS_PER_YEAR
from institutional_portfolio.portfolio_construction.returns import SampleMode
from institutional_portfolio.risk.analytics import (
    DEFAULT_CONFIDENCE_LEVEL,
    DEFAULT_ROLLING_WINDOWS,
    DEFAULT_VAR_LOOKBACK_DAYS,
    calculate_drawdown_path,
    calculate_rolling_historical_var_es,
    calculate_rolling_risk_metrics,
)

RISK_METHODOLOGY_PREFIX = "risk_historical"
VAR_MODEL_NAME = "HISTORICAL_SIMULATION"


@dataclass(frozen=True)
class RiskLoadSummary:
    """Inserted row counts for one governed risk generation run."""

    drawdown_rows_inserted: int
    rolling_metric_rows_inserted: int
    var_rows_inserted: int
    portfolios_processed: int
    sample_mode: SampleMode
    methodology_version: str


@dataclass(frozen=True)
class _SourceLineage:
    result_type: str
    weight_as_of_date: date
    rebalancing_assumption: str
    reporting_currency: str


def generate_risk_analytics(
    database_path: str | Path,
    sample_mode: SampleMode = "CORE",
) -> RiskLoadSummary:
    """Generate and idempotently persist drawdown, rolling, and tail-risk results."""
    path = resolve_database_path(database_path)
    source_methodology = f"{PERFORMANCE_METHODOLOGY_PREFIX}_{sample_mode.lower()}_v1"
    methodology = f"{RISK_METHODOLOGY_PREFIX}_{sample_mode.lower()}_v1"
    source = _load_performance_returns(path, sample_mode, source_methodology)

    drawdown_inserted = 0
    rolling_inserted = 0
    var_inserted = 0
    portfolios = tuple(sorted(str(value) for value in source["portfolio_id"].unique()))
    with duckdb.connect(str(path)) as connection:
        connection.execute("BEGIN TRANSACTION")
        try:
            for portfolio_id in portfolios:
                portfolio_source = source[source["portfolio_id"] == portfolio_id].copy()
                lineage = _extract_lineage(portfolio_source)
                portfolio_source = portfolio_source.set_index("return_date")
                return_frame = portfolio_source.loc[
                    :, ["portfolio_return", "benchmark_return", "active_return"]
                ]
                return_frame.index = pd.DatetimeIndex(return_frame.index)

                drawdowns = calculate_drawdown_path(return_frame["portfolio_return"])
                rolling = calculate_rolling_risk_metrics(
                    return_frame,
                    windows=DEFAULT_ROLLING_WINDOWS,
                    annualization_factor=TRADING_DAYS_PER_YEAR,
                )
                tail_risk = calculate_rolling_historical_var_es(
                    return_frame["portfolio_return"],
                    lookback_days=DEFAULT_VAR_LOOKBACK_DAYS,
                    confidence_level=DEFAULT_CONFIDENCE_LEVEL,
                    horizon_days=1,
                )
                drawdown_inserted += _load_drawdowns(
                    connection,
                    portfolio_id,
                    drawdowns,
                    lineage,
                    sample_mode,
                    source_methodology,
                    methodology,
                )
                rolling_inserted += _load_rolling_metrics(
                    connection,
                    portfolio_id,
                    rolling,
                    lineage,
                    sample_mode,
                    source_methodology,
                    methodology,
                )
                var_inserted += _load_var_results(
                    connection,
                    portfolio_id,
                    tail_risk,
                    lineage,
                    sample_mode,
                    source_methodology,
                    methodology,
                )
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise
    return RiskLoadSummary(
        drawdown_rows_inserted=drawdown_inserted,
        rolling_metric_rows_inserted=rolling_inserted,
        var_rows_inserted=var_inserted,
        portfolios_processed=len(portfolios),
        sample_mode=sample_mode,
        methodology_version=methodology,
    )


def _load_performance_returns(
    path: Path, sample_mode: SampleMode, methodology_version: str
) -> pd.DataFrame:
    with duckdb.connect(str(path), read_only=True) as connection:
        frame = connection.execute(
            "SELECT portfolio_id, return_date, portfolio_return, benchmark_return, "
            "active_return, reporting_currency, result_type, weight_as_of_date, "
            "rebalancing_assumption FROM portfolio_returns WHERE sample_mode = ? "
            "AND methodology_version = ? ORDER BY portfolio_id, return_date",
            [sample_mode, methodology_version],
        ).fetchdf()
    if frame.empty:
        raise ValueError(
            f"No governed {sample_mode} performance returns found for {methodology_version}"
        )
    return frame


def _extract_lineage(source: pd.DataFrame) -> _SourceLineage:
    columns = (
        "result_type",
        "weight_as_of_date",
        "rebalancing_assumption",
        "reporting_currency",
    )
    if any(source[column].nunique(dropna=False) != 1 for column in columns):
        raise ValueError("Performance source contains inconsistent portfolio lineage")
    row = source.iloc[0]
    weight_date = pd.Timestamp(row["weight_as_of_date"]).date()
    lineage = _SourceLineage(
        result_type=str(row["result_type"]),
        weight_as_of_date=weight_date,
        rebalancing_assumption=str(row["rebalancing_assumption"]),
        reporting_currency=str(row["reporting_currency"]),
    )
    if (
        lineage.result_type == "UNCLASSIFIED"
        or lineage.rebalancing_assumption == "UNCLASSIFIED"
        or lineage.reporting_currency != "CAD"
    ):
        raise ValueError("Performance source lineage is unclassified or not CAD")
    return lineage


def _lineage_columns(
    frame: pd.DataFrame,
    portfolio_id: str,
    lineage: _SourceLineage,
    sample_mode: SampleMode,
    source_methodology: str,
    methodology: str,
) -> pd.DataFrame:
    result = frame.copy()
    result["portfolio_id"] = portfolio_id
    result["reporting_currency"] = lineage.reporting_currency
    result["result_type"] = lineage.result_type
    result["weight_as_of_date"] = lineage.weight_as_of_date
    result["rebalancing_assumption"] = lineage.rebalancing_assumption
    result["sample_mode"] = sample_mode
    result["source_methodology_version"] = source_methodology
    result["methodology_version"] = methodology
    return result


def _load_drawdowns(
    connection: duckdb.DuckDBPyConnection,
    portfolio_id: str,
    drawdowns: pd.DataFrame,
    lineage: _SourceLineage,
    sample_mode: SampleMode,
    source_methodology: str,
    methodology: str,
) -> int:
    candidate = drawdowns.reset_index()
    for column in ("drawdown_date", "peak_date", "recovery_date"):
        candidate[column] = pd.to_datetime(candidate[column]).dt.date
    candidate = _lineage_columns(
        candidate, portfolio_id, lineage, sample_mode, source_methodology, methodology
    )
    columns = (
        "portfolio_id",
        "drawdown_date",
        "wealth_index",
        "running_peak",
        "drawdown",
        "peak_date",
        "recovery_date",
        "reporting_currency",
        "result_type",
        "weight_as_of_date",
        "rebalancing_assumption",
        "sample_mode",
        "source_methodology_version",
        "methodology_version",
    )
    keys = ("portfolio_id", "drawdown_date", "methodology_version")
    comparisons = (
        "ABS(t.wealth_index - c.wealth_index) > 0.0000000001",
        "ABS(t.running_peak - c.running_peak) > 0.0000000001",
        "ABS(t.drawdown - c.drawdown) > 0.0000000001",
        "t.peak_date IS DISTINCT FROM c.peak_date",
        "t.recovery_date IS DISTINCT FROM c.recovery_date",
        *_metadata_comparisons(),
    )
    connection.register("candidate_drawdowns", candidate.loc[:, columns])
    try:
        connection.execute(
            "UPDATE drawdowns AS t SET recovery_date = c.recovery_date "
            "FROM candidate_drawdowns AS c WHERE t.portfolio_id = c.portfolio_id "
            "AND t.drawdown_date = c.drawdown_date "
            "AND t.methodology_version = c.methodology_version "
            "AND t.recovery_date IS NULL AND c.recovery_date IS NOT NULL"
        )
        return _insert_new_rows(
            connection, "drawdowns", "candidate_drawdowns", columns, keys, comparisons
        )
    finally:
        connection.unregister("candidate_drawdowns")


def _load_rolling_metrics(
    connection: duckdb.DuckDBPyConnection,
    portfolio_id: str,
    rolling: pd.DataFrame,
    lineage: _SourceLineage,
    sample_mode: SampleMode,
    source_methodology: str,
    methodology: str,
) -> int:
    candidate = rolling.copy()
    candidate["metric_date"] = pd.to_datetime(candidate["metric_date"]).dt.date
    candidate["annualization_factor"] = TRADING_DAYS_PER_YEAR
    candidate = _lineage_columns(
        candidate, portfolio_id, lineage, sample_mode, source_methodology, methodology
    )
    columns = (
        "portfolio_id",
        "metric_date",
        "window_days",
        "metric_name",
        "metric_value",
        "metric_unit",
        "annualization_factor",
        "reporting_currency",
        "result_type",
        "weight_as_of_date",
        "rebalancing_assumption",
        "sample_mode",
        "source_methodology_version",
        "methodology_version",
    )
    keys = ("portfolio_id", "metric_date", "window_days", "metric_name", "methodology_version")
    comparisons = (
        "ABS(t.metric_value - c.metric_value) > 0.0000000001",
        "t.metric_unit IS DISTINCT FROM c.metric_unit",
        "t.annualization_factor IS DISTINCT FROM c.annualization_factor",
        *_metadata_comparisons(),
    )
    return _registered_insert(
        connection, "rolling_metrics", "candidate_rolling", candidate, columns, keys, comparisons
    )


def _load_var_results(
    connection: duckdb.DuckDBPyConnection,
    portfolio_id: str,
    tail_risk: pd.DataFrame,
    lineage: _SourceLineage,
    sample_mode: SampleMode,
    source_methodology: str,
    methodology: str,
) -> int:
    candidate = tail_risk.reset_index()
    candidate["forecast_date"] = pd.to_datetime(candidate["forecast_date"]).dt.date
    candidate["model_name"] = VAR_MODEL_NAME
    candidate = _lineage_columns(
        candidate, portfolio_id, lineage, sample_mode, source_methodology, methodology
    )
    columns = (
        "portfolio_id",
        "forecast_date",
        "model_name",
        "confidence_level",
        "horizon_days",
        "lookback_days",
        "var_loss",
        "expected_shortfall_loss",
        "reporting_currency",
        "result_type",
        "weight_as_of_date",
        "rebalancing_assumption",
        "sample_mode",
        "source_methodology_version",
        "methodology_version",
    )
    keys = (
        "portfolio_id",
        "forecast_date",
        "model_name",
        "confidence_level",
        "horizon_days",
        "methodology_version",
    )
    comparisons = (
        "t.lookback_days IS DISTINCT FROM c.lookback_days",
        "ABS(t.var_loss - c.var_loss) > 0.0000000001",
        "ABS(t.expected_shortfall_loss - c.expected_shortfall_loss) > 0.0000000001",
        *_metadata_comparisons(),
    )
    return _registered_insert(
        connection, "var_results", "candidate_var", candidate, columns, keys, comparisons
    )


def _metadata_comparisons() -> tuple[str, ...]:
    return (
        "t.reporting_currency IS DISTINCT FROM c.reporting_currency",
        "t.result_type IS DISTINCT FROM c.result_type",
        "t.weight_as_of_date IS DISTINCT FROM c.weight_as_of_date",
        "t.rebalancing_assumption IS DISTINCT FROM c.rebalancing_assumption",
        "t.sample_mode IS DISTINCT FROM c.sample_mode",
        "t.source_methodology_version IS DISTINCT FROM c.source_methodology_version",
    )


def _registered_insert(
    connection: duckdb.DuckDBPyConnection,
    table: str,
    candidate_name: str,
    candidate: pd.DataFrame,
    columns: tuple[str, ...],
    keys: tuple[str, ...],
    comparisons: tuple[str, ...],
) -> int:
    connection.register(candidate_name, candidate.loc[:, columns])
    try:
        return _insert_new_rows(connection, table, candidate_name, columns, keys, comparisons)
    finally:
        connection.unregister(candidate_name)


def _insert_new_rows(
    connection: duckdb.DuckDBPyConnection,
    table: str,
    candidate_name: str,
    columns: tuple[str, ...],
    keys: tuple[str, ...],
    comparisons: tuple[str, ...],
) -> int:
    join = " AND ".join(f"t.{key} = c.{key}" for key in keys)
    conflict = connection.execute(
        f"SELECT COUNT(*) FROM {table} AS t JOIN {candidate_name} AS c ON {join} "
        f"WHERE {' OR '.join(comparisons)}"
    ).fetchone()
    if conflict is not None and int(conflict[0]) > 0:
        raise ValueError(f"Risk result revision conflict in {table}")
    missing = connection.execute(
        f"SELECT COUNT(*) FROM {candidate_name} AS c WHERE NOT EXISTS "
        f"(SELECT 1 FROM {table} AS t WHERE {join})"
    ).fetchone()
    count = 0 if missing is None else int(missing[0])
    if count:
        names = ", ".join(columns)
        selected = ", ".join(f"c.{column}" for column in columns)
        connection.execute(
            f"INSERT INTO {table} ({names}) SELECT {selected} FROM {candidate_name} AS c "
            f"WHERE NOT EXISTS (SELECT 1 FROM {table} AS t WHERE {join})"
        )
    return count
