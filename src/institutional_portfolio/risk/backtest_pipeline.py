"""Governed persistence of VaR backtests and coverage summaries."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from institutional_portfolio.database import resolve_database_path
from institutional_portfolio.portfolio_construction.returns import SampleMode
from institutional_portfolio.risk.backtesting import backtest_var_forecasts
from institutional_portfolio.risk.pipeline import RISK_METHODOLOGY_PREFIX

BACKTEST_METHODOLOGY_PREFIX = "var_backtest_historical"


@dataclass(frozen=True)
class VaRBacktestLoadSummary:
    """Inserted row counts for one governed VaR-backtesting run."""

    backtest_rows_inserted: int
    summary_rows_inserted: int
    portfolios_processed: int
    sample_mode: SampleMode
    methodology_version: str


@dataclass(frozen=True)
class _BacktestLineage:
    reporting_currency: str
    result_type: str
    weight_as_of_date: date
    rebalancing_assumption: str
    source_performance_methodology: str


def generate_var_backtests(
    database_path: str | Path,
    sample_mode: SampleMode = "CORE",
) -> VaRBacktestLoadSummary:
    """Backtest stored forecasts against their governed same-date hypothetical returns."""
    path = resolve_database_path(database_path)
    source_var_methodology = f"{RISK_METHODOLOGY_PREFIX}_{sample_mode.lower()}_v1"
    methodology = f"{BACKTEST_METHODOLOGY_PREFIX}_{sample_mode.lower()}_v1"
    source = _load_sources(path, sample_mode, source_var_methodology)
    grouping = ["portfolio_id", "model_name", "confidence_level", "horizon_days"]
    groups = tuple(source.groupby(grouping, sort=True, dropna=False))
    backtest_inserted = 0
    summary_inserted = 0
    with duckdb.connect(str(path)) as connection:
        connection.execute("BEGIN TRANSACTION")
        try:
            for _, group in groups:
                portfolio_id = str(group["portfolio_id"].iloc[0])
                model_name = str(group["model_name"].iloc[0])
                lineage = _extract_lineage(group)
                forecasts = group.set_index("forecast_date").loc[
                    :,
                    [
                        "var_loss",
                        "expected_shortfall_loss",
                        "confidence_level",
                        "horizon_days",
                    ],
                ]
                forecasts.index = pd.DatetimeIndex(forecasts.index)
                realized = pd.Series(
                    group["realized_return"].to_numpy(dtype=float),
                    index=pd.DatetimeIndex(group["forecast_date"]),
                    name="realized_return",
                )
                rows, coverage = backtest_var_forecasts(forecasts, realized)
                daily_candidate = rows.reset_index()
                daily_candidate["forecast_date"] = pd.to_datetime(
                    daily_candidate["forecast_date"]
                ).dt.date
                daily_candidate["portfolio_id"] = portfolio_id
                daily_candidate["model_name"] = model_name
                daily_candidate["reporting_currency"] = lineage.reporting_currency
                daily_candidate["result_type"] = lineage.result_type
                daily_candidate["weight_as_of_date"] = lineage.weight_as_of_date
                daily_candidate["rebalancing_assumption"] = lineage.rebalancing_assumption
                daily_candidate["sample_mode"] = sample_mode
                daily_candidate["source_var_methodology"] = source_var_methodology
                daily_candidate["source_performance_methodology"] = (
                    lineage.source_performance_methodology
                )
                daily_candidate["methodology_version"] = methodology
                backtest_inserted += _load_daily(connection, daily_candidate)

                summary_candidate = pd.DataFrame([asdict(coverage)])
                summary_candidate["portfolio_id"] = portfolio_id
                summary_candidate["model_name"] = model_name
                summary_candidate["reporting_currency"] = lineage.reporting_currency
                summary_candidate["result_type"] = lineage.result_type
                summary_candidate["weight_as_of_date"] = lineage.weight_as_of_date
                summary_candidate["rebalancing_assumption"] = lineage.rebalancing_assumption
                summary_candidate["sample_mode"] = sample_mode
                summary_candidate["source_var_methodology"] = source_var_methodology
                summary_candidate["source_performance_methodology"] = (
                    lineage.source_performance_methodology
                )
                summary_candidate["methodology_version"] = methodology
                summary_inserted += _load_summary(connection, summary_candidate)
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise
    portfolios = int(source["portfolio_id"].nunique())
    return VaRBacktestLoadSummary(
        backtest_rows_inserted=backtest_inserted,
        summary_rows_inserted=summary_inserted,
        portfolios_processed=portfolios,
        sample_mode=sample_mode,
        methodology_version=methodology,
    )


def _load_sources(path: Path, sample_mode: SampleMode, var_methodology: str) -> pd.DataFrame:
    with duckdb.connect(str(path), read_only=True) as connection:
        frame = connection.execute(
            "SELECT vr.portfolio_id, vr.forecast_date, vr.model_name, "
            "CAST(vr.confidence_level AS DOUBLE) AS confidence_level, vr.horizon_days, "
            "CAST(vr.var_loss AS DOUBLE) AS var_loss, "
            "CAST(vr.expected_shortfall_loss AS DOUBLE) AS expected_shortfall_loss, "
            "vr.reporting_currency, vr.result_type, vr.weight_as_of_date, "
            "vr.rebalancing_assumption, vr.source_methodology_version "
            "AS source_performance_methodology, CAST(pr.portfolio_return AS DOUBLE) "
            "AS realized_return FROM var_results AS vr LEFT JOIN portfolio_returns AS pr "
            "ON pr.portfolio_id = vr.portfolio_id AND pr.return_date = vr.forecast_date "
            "AND pr.methodology_version = vr.source_methodology_version "
            "WHERE vr.sample_mode = ? AND vr.methodology_version = ? "
            "ORDER BY vr.portfolio_id, vr.model_name, vr.confidence_level, "
            "vr.horizon_days, vr.forecast_date",
            [sample_mode, var_methodology],
        ).fetchdf()
    if frame.empty:
        raise ValueError(f"No governed {sample_mode} VaR forecasts found for {var_methodology}")
    if frame["realized_return"].isna().any():
        row = frame.loc[frame["realized_return"].isna()].iloc[0]
        raise ValueError(
            f"Missing realized return for {row['portfolio_id']}/{row['forecast_date']}"
        )
    return frame


def _extract_lineage(group: pd.DataFrame) -> _BacktestLineage:
    columns = (
        "reporting_currency",
        "result_type",
        "weight_as_of_date",
        "rebalancing_assumption",
        "source_performance_methodology",
    )
    if any(group[column].nunique(dropna=False) != 1 for column in columns):
        raise ValueError("VaR forecast source contains inconsistent lineage")
    row = group.iloc[0]
    weight_value = str(row["weight_as_of_date"])
    lineage = _BacktestLineage(
        reporting_currency=str(row["reporting_currency"]),
        result_type=str(row["result_type"]),
        weight_as_of_date=pd.Timestamp(weight_value).date(),
        rebalancing_assumption=str(row["rebalancing_assumption"]),
        source_performance_methodology=str(row["source_performance_methodology"]),
    )
    if (
        lineage.reporting_currency != "CAD"
        or lineage.result_type == "UNCLASSIFIED"
        or lineage.rebalancing_assumption == "UNCLASSIFIED"
        or lineage.source_performance_methodology == "UNCLASSIFIED"
        or weight_value == "NaT"
    ):
        raise ValueError("VaR forecast lineage is unclassified or not CAD")
    return lineage


def _load_daily(connection: duckdb.DuckDBPyConnection, candidate: pd.DataFrame) -> int:
    columns = (
        "portfolio_id",
        "forecast_date",
        "model_name",
        "confidence_level",
        "horizon_days",
        "realized_return",
        "realized_loss",
        "var_loss",
        "expected_shortfall_loss",
        "breach_flag",
        "reporting_currency",
        "result_type",
        "weight_as_of_date",
        "rebalancing_assumption",
        "sample_mode",
        "source_var_methodology",
        "source_performance_methodology",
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
        "ABS(t.realized_return-c.realized_return)>0.0000000001",
        "ABS(t.realized_loss-c.realized_loss)>0.0000000001",
        "ABS(t.var_loss-c.var_loss)>0.0000000001",
        "ABS(t.expected_shortfall_loss-c.expected_shortfall_loss)>0.0000000001",
        "t.breach_flag IS DISTINCT FROM c.breach_flag",
        *_lineage_comparisons(),
    )
    return _registered_insert(
        connection, "var_backtests", "candidate_backtests", candidate, columns, keys, comparisons
    )


def _load_summary(connection: duckdb.DuckDBPyConnection, candidate: pd.DataFrame) -> int:
    columns = (
        "portfolio_id",
        "first_forecast_date",
        "last_forecast_date",
        "model_name",
        "confidence_level",
        "horizon_days",
        "observations",
        "expected_breaches",
        "observed_breaches",
        "expected_breach_rate",
        "observed_breach_rate",
        "kupiec_lr_statistic",
        "kupiec_p_value",
        "coverage_status",
        "average_var_loss",
        "average_expected_shortfall_loss",
        "average_breach_loss",
        "maximum_realized_loss",
        "reporting_currency",
        "result_type",
        "weight_as_of_date",
        "rebalancing_assumption",
        "sample_mode",
        "source_var_methodology",
        "source_performance_methodology",
        "methodology_version",
    )
    keys = (
        "portfolio_id",
        "last_forecast_date",
        "model_name",
        "confidence_level",
        "horizon_days",
        "sample_mode",
        "methodology_version",
    )
    numeric = (
        "expected_breaches",
        "expected_breach_rate",
        "observed_breach_rate",
        "kupiec_lr_statistic",
        "kupiec_p_value",
        "average_var_loss",
        "average_expected_shortfall_loss",
        "maximum_realized_loss",
    )
    comparisons = tuple(f"ABS(t.{name}-c.{name})>0.0000000001" for name in numeric) + (
        "t.first_forecast_date IS DISTINCT FROM c.first_forecast_date",
        "t.observations IS DISTINCT FROM c.observations",
        "t.observed_breaches IS DISTINCT FROM c.observed_breaches",
        "t.coverage_status IS DISTINCT FROM c.coverage_status",
        "(t.average_breach_loss IS NULL AND c.average_breach_loss IS NOT NULL)",
        "(t.average_breach_loss IS NOT NULL AND c.average_breach_loss IS NULL)",
        "ABS(t.average_breach_loss-c.average_breach_loss)>0.0000000001",
        *_lineage_comparisons(),
    )
    return _registered_insert(
        connection,
        "var_backtest_summaries",
        "candidate_summaries",
        candidate,
        columns,
        keys,
        comparisons,
    )


def _lineage_comparisons() -> tuple[str, ...]:
    return (
        "t.reporting_currency IS DISTINCT FROM c.reporting_currency",
        "t.result_type IS DISTINCT FROM c.result_type",
        "t.weight_as_of_date IS DISTINCT FROM c.weight_as_of_date",
        "t.rebalancing_assumption IS DISTINCT FROM c.rebalancing_assumption",
        "t.sample_mode IS DISTINCT FROM c.sample_mode",
        "t.source_var_methodology IS DISTINCT FROM c.source_var_methodology",
        "t.source_performance_methodology IS DISTINCT FROM c.source_performance_methodology",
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
        join = " AND ".join(f"t.{key}=c.{key}" for key in keys)
        conflict_row = connection.execute(
            f"SELECT COUNT(*) FROM {table} t JOIN {candidate_name} c ON {join} "
            f"WHERE {' OR '.join(comparisons)}"
        ).fetchone()
        conflict = 0 if conflict_row is None else int(conflict_row[0])
        if conflict:
            raise ValueError(f"VaR backtest revision conflict in {table}")
        missing_row = connection.execute(
            f"SELECT COUNT(*) FROM {candidate_name} c WHERE NOT EXISTS "
            f"(SELECT 1 FROM {table} t WHERE {join})"
        ).fetchone()
        missing = 0 if missing_row is None else int(missing_row[0])
        if missing:
            names = ", ".join(columns)
            selected = ", ".join(f"c.{name}" for name in columns)
            connection.execute(
                f"INSERT INTO {table} ({names}) SELECT {selected} FROM {candidate_name} c "
                f"WHERE NOT EXISTS (SELECT 1 FROM {table} t WHERE {join})"
            )
        return missing
    finally:
        connection.unregister(candidate_name)
