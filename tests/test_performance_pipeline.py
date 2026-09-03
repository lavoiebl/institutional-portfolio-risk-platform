"""Integration tests for governed performance persistence."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
import pytest

from institutional_portfolio.data_ingestion.pipeline import ASSET_UNIVERSE, METHODOLOGY_VERSION
from institutional_portfolio.database import build_database
from institutional_portfolio.performance.pipeline import generate_performance_analytics
from institutional_portfolio.portfolio_construction.loader import load_portfolio_specs


def _performance_database(tmp_path: Path) -> Path:
    path = build_database(tmp_path / "performance.duckdb")
    dates = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09", "2026-01-12"]
    with duckdb.connect(str(path)) as connection:
        for asset_index, asset in enumerate(ASSET_UNIVERSE):
            connection.execute(
                "INSERT INTO asset_classes (asset_class_id, name) VALUES (?, ?) "
                "ON CONFLICT DO NOTHING",
                [asset.asset_class_id, asset.asset_class_name],
            )
            connection.execute(
                "INSERT INTO assets (asset_id, ticker, asset_name, asset_class_id, "
                "trading_currency, provider, provider_symbol) VALUES (?, ?, ?, ?, ?, 'TEST', ?)",
                [
                    asset.asset_id,
                    asset.ticker,
                    asset.asset_name,
                    asset.asset_class_id,
                    asset.trading_currency,
                    asset.ticker,
                ],
            )
            for day_index, return_date in enumerate(dates):
                sign = -1 if day_index in (2, 4) else 1
                daily_return = sign * (asset_index + 1) * (0.0005 + day_index * 0.0001)
                connection.execute(
                    "INSERT INTO daily_returns (asset_id, return_date, daily_return, "
                    "reporting_currency, return_source, methodology_version, source_run_id) "
                    "VALUES (?, ?, ?, 'CAD', 'TEST', ?, 'run')",
                    [asset.asset_id, return_date, daily_return, METHODOLOGY_VERSION],
                )
        connection.execute(
            "INSERT INTO reference_rates (series_id, rate_date, annualized_rate, rate_unit, "
            "provider, source_run_id) VALUES "
            "('V80691344', DATE '2026-01-02', 0.03, 'DECIMAL', 'TEST', 'run')"
        )
    load_portfolio_specs(path)
    return path


def test_performance_pipeline_is_idempotent_and_lineage_complete(tmp_path: Path) -> None:
    path = _performance_database(tmp_path)
    first = generate_performance_analytics(path, date(2026, 1, 12))
    second = generate_performance_analytics(path, date(2026, 1, 12))
    assert first.portfolios_processed == 5
    assert first.portfolio_return_rows_inserted == 25
    assert first.performance_metric_rows_inserted > 50
    assert second.portfolio_return_rows_inserted == 0
    assert second.performance_metric_rows_inserted == 0

    with duckdb.connect(str(path)) as connection:
        result_types = {
            str(row[0])
            for row in connection.execute(
                "SELECT DISTINCT result_type FROM portfolio_returns"
            ).fetchall()
        }
        reconciliation = connection.execute(
            "SELECT MAX(ABS(active_return - (portfolio_return - benchmark_return))) "
            "FROM portfolio_returns"
        ).fetchone()
        lineage_errors = connection.execute(
            "SELECT COUNT(*) FROM vw_data_quality_checks "
            "WHERE check_name = 'UNCLASSIFIED_PERFORMANCE_LINEAGE'"
        ).fetchone()
        metric_rows = connection.execute("SELECT COUNT(*) FROM vw_performance_metrics").fetchone()
        lineage_chain = connection.execute(
            "SELECT COUNT(*) FROM portfolio_returns "
            "WHERE methodology_version = 'performance_daily_constant_weight_core_v2' "
            "AND source_return_methodology_version = ?",
            [METHODOLOGY_VERSION],
        ).fetchone()
        metric_lineage_chain = connection.execute(
            "SELECT COUNT(*) FROM performance_metrics "
            "WHERE methodology_version = 'performance_daily_constant_weight_core_v2' "
            "AND source_return_methodology_version = ?",
            [METHODOLOGY_VERSION],
        ).fetchone()
    assert result_types == {
        "HYPOTHETICAL_STATIC_BACKCAST",
        "IN_SAMPLE_OPTIMIZED_BACKCAST",
        "HYPOTHETICAL_RULE_BACKCAST",
    }
    assert reconciliation is not None and float(reconciliation[0]) <= 1e-10
    assert lineage_errors == (0,)
    assert metric_rows == (first.performance_metric_rows_inserted,)
    assert lineage_chain == (first.portfolio_return_rows_inserted,)
    assert metric_lineage_chain == (first.performance_metric_rows_inserted,)


def test_performance_revision_conflict_is_rejected(tmp_path: Path) -> None:
    path = _performance_database(tmp_path)
    generate_performance_analytics(path, date(2026, 1, 12))
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "UPDATE portfolio_returns SET portfolio_return = portfolio_return + 0.01 "
            "WHERE portfolio_id = 'BENCHMARK_60_40_V1' AND return_date = DATE '2026-01-06'"
        )
    with pytest.raises(ValueError, match="revision conflict"):
        generate_performance_analytics(path, date(2026, 1, 12))


def test_quality_view_detects_active_return_reconciliation_error(tmp_path: Path) -> None:
    path = _performance_database(tmp_path)
    generate_performance_analytics(path, date(2026, 1, 12))
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "UPDATE portfolio_returns SET active_return = active_return + 0.01 "
            "WHERE portfolio_id = 'POLICY_V1' AND return_date = DATE '2026-01-06'"
        )
        count = connection.execute(
            "SELECT COUNT(*) FROM vw_data_quality_checks "
            "WHERE check_name = 'ACTIVE_RETURN_RECONCILIATION'"
        ).fetchone()
    assert count == (1,)


def test_performance_source_lineage_revision_is_rejected(tmp_path: Path) -> None:
    path = _performance_database(tmp_path)
    generate_performance_analytics(path, date(2026, 1, 12))
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "UPDATE portfolio_returns SET source_return_methodology_version = 'wrong_v1' "
            "WHERE portfolio_id = 'POLICY_V1'"
        )
        quality = connection.execute(
            "SELECT COUNT(*) FROM vw_data_quality_checks "
            "WHERE check_name IN ('UNCLASSIFIED_PERFORMANCE_LINEAGE', "
            "'MISSING_PERFORMANCE_RETURN_SOURCE')"
        ).fetchone()
    assert quality is not None and quality[0] > 0
    with pytest.raises(ValueError, match="revision conflict"):
        generate_performance_analytics(path, date(2026, 1, 12))
