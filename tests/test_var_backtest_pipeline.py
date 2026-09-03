"""Integration tests for governed VaR-backtest persistence."""

from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from institutional_portfolio.database import build_database
from institutional_portfolio.risk import generate_risk_analytics, generate_var_backtests


def _backtest_database(tmp_path: Path) -> Path:
    path = build_database(tmp_path / "backtest.duckdb")
    dates = pd.bdate_range("2025-01-02", periods=260)
    values = 0.0002 + 0.008 * np.sin(np.arange(260) / 8)
    values[[253, 257]] = [-0.04, -0.05]
    frame = pd.DataFrame(
        {
            "portfolio_id": "TEST_PORTFOLIO",
            "return_date": dates.date,
            "portfolio_return": values,
            "benchmark_return": values * 0.9,
            "active_return": values * 0.1,
            "reporting_currency": "CAD",
            "result_type": "HYPOTHETICAL_STATIC_BACKCAST",
            "weight_as_of_date": pd.Timestamp("2025-01-01").date(),
            "rebalancing_assumption": "DAILY_CONSTANT_WEIGHT",
            "sample_mode": "CORE",
            "source_return_methodology_version": "total_return_cad_canadian_calendar_v2",
            "methodology_version": "performance_daily_constant_weight_core_v2",
        }
    )
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "INSERT INTO portfolios (portfolio_id, portfolio_name, version, "
            "construction_method, base_currency, methodology_version) VALUES "
            "('TEST_PORTFOLIO', 'Test Portfolio', '1', 'TEST', 'CAD', 'test_v1')"
        )
        connection.register("backtest_source", frame)
        try:
            connection.execute(
                "INSERT INTO portfolio_returns (portfolio_id, return_date, portfolio_return, "
                "benchmark_return, active_return, reporting_currency, result_type, "
                "weight_as_of_date, rebalancing_assumption, sample_mode, "
                "source_return_methodology_version, methodology_version) "
                "SELECT portfolio_id, return_date, portfolio_return, benchmark_return, "
                "active_return, reporting_currency, result_type, weight_as_of_date, "
                "rebalancing_assumption, sample_mode, source_return_methodology_version, "
                "methodology_version FROM backtest_source"
            )
        finally:
            connection.unregister("backtest_source")
    generate_risk_analytics(path)
    return path


def test_backtest_pipeline_reconciles_and_is_idempotent(tmp_path: Path) -> None:
    path = _backtest_database(tmp_path)
    first = generate_var_backtests(path)
    second = generate_var_backtests(path)
    assert first.backtest_rows_inserted == 8
    assert first.summary_rows_inserted == 1
    assert first.portfolios_processed == 1
    assert second.backtest_rows_inserted == 0
    assert second.summary_rows_inserted == 0

    with duckdb.connect(str(path)) as connection:
        counts = connection.execute(
            "SELECT observations, observed_breaches FROM vw_var_backtest_summary"
        ).fetchone()
        flags = connection.execute(
            "SELECT COUNT(*) FROM var_backtests "
            "WHERE breach_flag IS DISTINCT FROM (realized_return < -var_loss)"
        ).fetchone()
        quality = connection.execute(
            "SELECT COUNT(*) FROM vw_data_quality_checks WHERE check_name IN "
            "('VAR_BREACH_RECONCILIATION', 'UNCLASSIFIED_BACKTEST_LINEAGE', "
            "'VAR_BACKTEST_SUMMARY_RECONCILIATION')"
        ).fetchone()
    assert counts is not None and counts[0] == 8 and counts[1] >= 2
    assert flags == (0,)
    assert quality == (0,)


def test_backtest_revision_conflict_rolls_back(tmp_path: Path) -> None:
    path = _backtest_database(tmp_path)
    generate_var_backtests(path)
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "UPDATE var_backtests SET realized_loss = realized_loss + 0.01 "
            "WHERE forecast_date = (SELECT MIN(forecast_date) FROM var_backtests)"
        )
        before = connection.execute("SELECT COUNT(*) FROM var_backtest_summaries").fetchone()
    with pytest.raises(ValueError, match="revision conflict"):
        generate_var_backtests(path)
    with duckdb.connect(str(path)) as connection:
        after = connection.execute("SELECT COUNT(*) FROM var_backtest_summaries").fetchone()
    assert before == after


def test_missing_realized_return_is_rejected(tmp_path: Path) -> None:
    path = _backtest_database(tmp_path)
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "DELETE FROM portfolio_returns WHERE return_date = "
            "(SELECT MIN(forecast_date) FROM var_results)"
        )
    with pytest.raises(ValueError, match="Missing realized return"):
        generate_var_backtests(path)
