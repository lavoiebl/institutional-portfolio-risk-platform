"""Quality-gated, deterministic CSV exports for the Power BI semantic model."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb

from institutional_portfolio.database import resolve_database_path

EXPORT_METHODOLOGY = "powerbi_export_v2"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class ExportContract:
    """One explicitly governed Power BI CSV contract."""

    name: str
    source_relation: str
    query: str
    columns: tuple[str, ...]
    business_key: tuple[str, ...]
    order_by: tuple[str, ...]


@dataclass(frozen=True)
class ExportedDataset:
    """Validated metadata for one generated CSV."""

    name: str
    source_relation: str
    row_count: int
    column_count: int
    content_sha256: str
    output_path: str


@dataclass(frozen=True)
class PowerBIExportSummary:
    """Outcome and audit metadata for a complete export package."""

    export_run_id: str
    quality_status: str
    datasets_exported: int
    total_rows: int
    log_rows_inserted: int
    output_directory: Path
    manifest_path: Path
    methodology_version: str


def _contract(
    name: str,
    source: str,
    columns: tuple[str, ...],
    business_key: tuple[str, ...],
    order_by: tuple[str, ...] | None = None,
) -> ExportContract:
    selected = ", ".join(columns)
    return ExportContract(
        name=name,
        source_relation=source,
        query=f"SELECT {selected} FROM {source}",
        columns=columns,
        business_key=business_key,
        order_by=order_by or business_key,
    )


POWERBI_EXPORT_CONTRACTS = (
    _contract(
        "dim_portfolios",
        "portfolios",
        (
            "portfolio_id",
            "portfolio_name",
            "version",
            "construction_method",
            "benchmark_portfolio_id",
            "base_currency",
            "methodology_version",
            "is_active",
        ),
        ("portfolio_id",),
    ),
    _contract(
        "dim_asset_classes",
        "asset_classes",
        ("asset_class_id", "name", "description"),
        ("asset_class_id",),
    ),
    _contract(
        "dim_assets",
        "assets",
        (
            "asset_id",
            "ticker",
            "asset_name",
            "asset_class_id",
            "trading_currency",
            "provider",
            "provider_symbol",
            "is_active",
        ),
        ("asset_id",),
    ),
    _contract(
        "dim_scenarios",
        "stress_scenarios",
        (
            "scenario_id",
            "scenario_name",
            "scenario_type",
            "version",
            "description",
            "historical_start_date",
            "historical_end_date",
            "reporting_currency",
            "calculation_method",
            "methodology_version",
        ),
        ("scenario_id",),
    ),
    ExportContract(
        name="dim_dates",
        source_relation="governed_calendar_query",
        query=(
            "SELECT CAST(calendar_date AS DATE) AS calendar_date, "
            "YEAR(calendar_date) AS year, QUARTER(calendar_date) AS quarter_number, "
            "'Q' || CAST(QUARTER(calendar_date) AS VARCHAR) AS quarter_label, "
            "MONTH(calendar_date) AS month_number, MONTHNAME(calendar_date) AS month_name, "
            "STRFTIME(calendar_date, '%Y-%m') AS year_month, "
            "CAST(DATE_TRUNC('month', calendar_date) AS DATE) AS month_start, "
            "calendar_date = LAST_DAY(calendar_date) AS is_month_end "
            "FROM GENERATE_SERIES((SELECT MIN(return_date) FROM portfolio_returns), "
            "(SELECT MAX(return_date) FROM portfolio_returns), INTERVAL 1 DAY) "
            "AS dates(calendar_date)"
        ),
        columns=(
            "calendar_date",
            "year",
            "quarter_number",
            "quarter_label",
            "month_number",
            "month_name",
            "year_month",
            "month_start",
            "is_month_end",
        ),
        business_key=("calendar_date",),
        order_by=("calendar_date",),
    ),
    _contract(
        "fact_allocations",
        "vw_portfolio_weights",
        (
            "portfolio_id",
            "effective_date",
            "asset_id",
            "weight",
            "weight_type",
            "base_currency",
            "methodology_version",
        ),
        ("portfolio_id", "effective_date", "asset_id", "weight_type", "methodology_version"),
    ),
    _contract(
        "fact_daily_returns",
        "vw_portfolio_vs_benchmark",
        (
            "portfolio_id",
            "benchmark_portfolio_id",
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
        ),
        ("portfolio_id", "return_date", "sample_mode", "methodology_version"),
    ),
    _contract(
        "fact_monthly_returns",
        "vw_monthly_returns",
        (
            "portfolio_id",
            "month_start",
            "portfolio_return",
            "benchmark_return",
            "reporting_currency",
            "result_type",
            "weight_as_of_date",
            "rebalancing_assumption",
            "sample_mode",
            "source_return_methodology_version",
            "methodology_version",
        ),
        ("portfolio_id", "month_start", "sample_mode", "methodology_version"),
    ),
    _contract(
        "fact_performance_metrics",
        "vw_performance_metrics",
        (
            "portfolio_id",
            "benchmark_portfolio_id",
            "as_of_date",
            "sample_start_date",
            "observation_count",
            "sample_mode",
            "result_type",
            "weight_as_of_date",
            "rebalancing_assumption",
            "metric_name",
            "metric_value",
            "metric_unit",
            "reporting_currency",
            "annualization_factor",
            "risk_free_series_id",
            "source_return_methodology_version",
            "methodology_version",
        ),
        ("portfolio_id", "as_of_date", "sample_mode", "metric_name", "methodology_version"),
    ),
    _contract(
        "fact_drawdowns",
        "vw_drawdowns",
        (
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
        ),
        ("portfolio_id", "drawdown_date", "sample_mode", "methodology_version"),
    ),
    _contract(
        "fact_rolling_risk",
        "vw_rolling_risk",
        (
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
        ),
        (
            "portfolio_id",
            "metric_date",
            "window_days",
            "metric_name",
            "sample_mode",
            "methodology_version",
        ),
    ),
    _contract(
        "fact_var_backtests",
        "vw_var_breaches",
        (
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
        ),
        (
            "portfolio_id",
            "forecast_date",
            "model_name",
            "confidence_level",
            "horizon_days",
            "sample_mode",
            "methodology_version",
        ),
    ),
    _contract(
        "fact_var_backtest_summary",
        "vw_var_backtest_summary",
        (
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
        ),
        (
            "portfolio_id",
            "last_forecast_date",
            "model_name",
            "confidence_level",
            "horizon_days",
            "sample_mode",
            "methodology_version",
        ),
    ),
    _contract(
        "fact_risk_contributions",
        "vw_risk_contributions",
        (
            "portfolio_id",
            "as_of_date",
            "asset_id",
            "weight",
            "marginal_contribution",
            "component_contribution",
            "pct_contribution",
            "portfolio_volatility",
            "observation_count",
            "sample_start_date",
            "lookback_observations",
            "diagonal_shrinkage",
            "annualization_factor",
            "reporting_currency",
            "result_type",
            "weight_as_of_date",
            "sample_mode",
            "source_methodology_version",
            "methodology_version",
        ),
        ("portfolio_id", "as_of_date", "asset_id", "methodology_version"),
    ),
    _contract(
        "fact_stress_tests",
        "vw_stress_test_results",
        (
            "scenario_id",
            "portfolio_id",
            "asset_id",
            "weight",
            "asset_impact",
            "contribution",
            "portfolio_impact",
            "impact_type",
            "reporting_currency",
            "result_type",
            "weight_as_of_date",
            "sample_mode",
            "source_methodology_version",
            "calculation_method",
            "methodology_version",
        ),
        ("scenario_id", "portfolio_id", "asset_id", "methodology_version"),
    ),
    _contract(
        "fact_rebalance_runs",
        "vw_rebalance_runs",
        (
            "rebalance_run_id",
            "portfolio_id",
            "as_of_date",
            "status",
            "recommendation",
            "rule_version",
            "assumed_reset_date",
            "drift_return_start_date",
            "drift_observation_count",
            "snapshot_type",
            "sample_mode",
            "result_type",
            "weight_as_of_date",
            "source_methodology_version",
            "drift_method",
            "breach_count",
            "turnover",
            "estimated_cost",
            "pre_trade_volatility",
            "post_trade_volatility",
            "covariance_lookback",
            "covariance_shrinkage",
            "annualization_factor",
            "reporting_currency",
            "methodology_version",
        ),
        ("rebalance_run_id",),
    ),
    _contract(
        "fact_rebalance_trades",
        "vw_rebalance_trades",
        (
            "rebalance_run_id",
            "portfolio_id",
            "asset_id",
            "current_weight",
            "target_weight",
            "lower_band",
            "upper_band",
            "breach_flag",
            "trade_weight",
            "post_trade_weight",
            "action",
            "estimated_cost",
            "cost_bps",
            "reporting_currency",
            "methodology_version",
        ),
        ("rebalance_run_id", "asset_id"),
    ),
)


def export_powerbi_datasets(
    database_path: str | Path,
    output_directory: str | Path,
    as_of_date: date,
    *,
    contracts: tuple[ExportContract, ...] | None = None,
    validate_as_of: bool | None = None,
) -> PowerBIExportSummary:
    """Validate, export, checksum, and audit a complete Power BI CSV package."""
    path = resolve_database_path(database_path)
    selected = contracts if contracts is not None else POWERBI_EXPORT_CONTRACTS
    if not selected or len({contract.name for contract in selected}) != len(selected):
        raise ValueError("Export contracts must be non-empty with unique names")
    should_validate_as_of = contracts is None if validate_as_of is None else validate_as_of
    output = Path(output_directory).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    export_run_id = f"POWERBI_{as_of_date:%Y%m%d}_{EXPORT_METHODOLOGY}"

    with duckdb.connect(str(path), read_only=True) as connection:
        quality_status = _quality_status(connection)
        if should_validate_as_of:
            _validate_analysis_dates(connection, as_of_date)
        for contract in selected:
            _validate_contract(connection, contract)

    staging = Path(tempfile.mkdtemp(prefix="powerbi_staging_", dir=output))
    try:
        datasets = _write_staged_exports(path, staging, output, selected)
        log_inserted = _validate_and_log(path, export_run_id, as_of_date, quality_status, datasets)
        for dataset in datasets:
            os.replace(staging / f"{dataset.name}.csv", output / f"{dataset.name}.csv")
        manifest_path = output / "powerbi_export_manifest.json"
        staged_manifest = staging / manifest_path.name
        staged_manifest.write_text(
            _manifest_json(export_run_id, as_of_date, quality_status, datasets),
            encoding="utf-8",
            newline="\n",
        )
        os.replace(staged_manifest, manifest_path)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return PowerBIExportSummary(
        export_run_id=export_run_id,
        quality_status=quality_status,
        datasets_exported=len(datasets),
        total_rows=sum(dataset.row_count for dataset in datasets),
        log_rows_inserted=log_inserted,
        output_directory=output,
        manifest_path=manifest_path,
        methodology_version=EXPORT_METHODOLOGY,
    )


def _quality_status(connection: duckdb.DuckDBPyConnection) -> str:
    counts = {
        str(severity): int(count)
        for severity, count in connection.execute(
            "SELECT severity, COUNT(*) FROM vw_data_quality_checks GROUP BY severity"
        ).fetchall()
    }
    if counts.get("ERROR", 0):
        raise ValueError(
            f"Power BI export blocked by {counts['ERROR']} governed data-quality errors"
        )
    return "WARNING" if counts.get("WARNING", 0) else "PASS"


def _validate_analysis_dates(connection: duckdb.DuckDBPyConnection, as_of_date: date) -> None:
    checks = {
        "performance_metrics": "SELECT MAX(as_of_date) FROM performance_metrics",
        "risk_contributions": "SELECT MAX(as_of_date) FROM risk_contributions",
        "rebalance_runs": "SELECT MAX(as_of_date) FROM rebalance_runs",
    }
    for name, query in checks.items():
        actual = connection.execute(query).fetchone()
        if actual is None or actual[0] != as_of_date:
            value = None if actual is None else actual[0]
            raise ValueError(f"{name} as-of date {value} does not match requested {as_of_date}")


def _validate_contract(connection: duckdb.DuckDBPyConnection, contract: ExportContract) -> None:
    actual_columns = tuple(
        str(row[0]) for row in connection.execute(f"DESCRIBE ({contract.query})").fetchall()
    )
    if actual_columns != contract.columns:
        raise ValueError(f"Export column contract mismatch for {contract.name}: {actual_columns}")
    if not set(contract.business_key) <= set(contract.columns):
        raise ValueError(f"Business key is not present in {contract.name} columns")
    if not set(contract.order_by) <= set(contract.columns):
        raise ValueError(f"Sort columns are not present in {contract.name} columns")
    key = ", ".join(contract.business_key)
    distinct_expression = (
        contract.business_key[0] if len(contract.business_key) == 1 else f"({key})"
    )
    null_predicate = " OR ".join(f"{column} IS NULL" for column in contract.business_key)
    row = connection.execute(
        "SELECT COUNT(*) AS rows, "
        f"COUNT(DISTINCT {distinct_expression}) AS distinct_keys, "
        f"COUNT(*) FILTER (WHERE {null_predicate}) AS null_keys "
        f"FROM ({contract.query}) AS export_source"
    ).fetchone()
    if row is None or int(row[0]) == 0:
        raise ValueError(f"Required Power BI dataset is empty: {contract.name}")
    if int(row[0]) != int(row[1]) or int(row[2]) != 0:
        raise ValueError(f"Duplicate or null business keys in export: {contract.name}")


def _write_staged_exports(
    database_path: Path,
    staging: Path,
    output: Path,
    contracts: tuple[ExportContract, ...],
) -> tuple[ExportedDataset, ...]:
    datasets: list[ExportedDataset] = []
    with duckdb.connect(str(database_path), read_only=True) as connection:
        for contract in contracts:
            staged_file = staging / f"{contract.name}.csv"
            order = ", ".join(contract.order_by)
            escaped_path = str(staged_file).replace("'", "''")
            connection.execute(
                f"COPY ({contract.query} ORDER BY {order}) TO '{escaped_path}' "
                "(FORMAT CSV, HEADER TRUE, DELIMITER ',', NULL '')"
            )
            count_row = connection.execute(
                f"SELECT COUNT(*) FROM ({contract.query}) AS export_source"
            ).fetchone()
            if count_row is None:
                raise ValueError(f"Could not count export rows for {contract.name}")
            row_count = int(count_row[0])
            datasets.append(
                ExportedDataset(
                    name=contract.name,
                    source_relation=contract.source_relation,
                    row_count=row_count,
                    column_count=len(contract.columns),
                    content_sha256=hashlib.sha256(staged_file.read_bytes()).hexdigest(),
                    output_path=_portable_path(output / staged_file.name),
                )
            )
    return tuple(datasets)


def _portable_path(path: Path) -> str:
    try:
        return path.relative_to(REPOSITORY_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def _validate_and_log(
    database_path: Path,
    export_run_id: str,
    as_of_date: date,
    quality_status: str,
    datasets: tuple[ExportedDataset, ...],
) -> int:
    inserted = 0
    with duckdb.connect(str(database_path)) as connection:
        connection.execute("BEGIN TRANSACTION")
        try:
            for dataset in datasets:
                candidate = (
                    dataset.row_count,
                    quality_status,
                    dataset.output_path,
                    dataset.source_relation,
                    dataset.column_count,
                    dataset.content_sha256,
                    as_of_date,
                    EXPORT_METHODOLOGY,
                )
                existing = connection.execute(
                    "SELECT row_count, quality_status, output_path, source_relation, "
                    "column_count, content_sha256, as_of_date, methodology_version "
                    "FROM powerbi_export_log WHERE export_run_id = ? AND export_name = ?",
                    [export_run_id, dataset.name],
                ).fetchone()
                if existing is not None:
                    if tuple(existing) != candidate:
                        raise ValueError(
                            f"Power BI export revision conflict for {export_run_id}/{dataset.name}"
                        )
                    continue
                connection.execute(
                    "INSERT INTO powerbi_export_log (export_run_id, export_name, row_count, "
                    "quality_status, output_path, source_relation, column_count, "
                    "content_sha256, as_of_date, methodology_version) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [export_run_id, dataset.name, *candidate],
                )
                inserted += 1
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise
    return inserted


def _manifest_json(
    export_run_id: str,
    as_of_date: date,
    quality_status: str,
    datasets: tuple[ExportedDataset, ...],
) -> str:
    payload = {
        "as_of_date": as_of_date.isoformat(),
        "datasets": [
            {
                "column_count": dataset.column_count,
                "content_sha256": dataset.content_sha256,
                "name": dataset.name,
                "output_path": dataset.output_path,
                "row_count": dataset.row_count,
                "source_relation": dataset.source_relation,
            }
            for dataset in datasets
        ],
        "export_run_id": export_run_id,
        "methodology_version": EXPORT_METHODOLOGY,
        "quality_status": quality_status,
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def main() -> None:
    """CLI for the governed Power BI export package."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database_path", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    summary = export_powerbi_datasets(args.database_path, args.output, args.as_of)
    print(
        f"Power BI exports generated: datasets={summary.datasets_exported}, "
        f"rows={summary.total_rows}, quality={summary.quality_status}, "
        f"log_rows_inserted={summary.log_rows_inserted}, "
        f"manifest={summary.manifest_path}"
    )


if __name__ == "__main__":
    main()
