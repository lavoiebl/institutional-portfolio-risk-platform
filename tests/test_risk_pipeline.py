"""Integration tests for governed risk-result persistence."""

from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from institutional_portfolio.database import build_database
from institutional_portfolio.risk import generate_risk_analytics


def _risk_database(tmp_path: Path) -> Path:
    path = build_database(tmp_path / "risk.duckdb")
    dates = pd.bdate_range("2025-01-02", periods=260)
    benchmark = 0.0002 + 0.004 * np.sin(np.arange(260) / 9)
    portfolio = 1.2 * benchmark + 0.001 * np.cos(np.arange(260) / 5)
    frame = pd.DataFrame(
        {
            "portfolio_id": "TEST_PORTFOLIO",
            "return_date": dates.date,
            "portfolio_return": portfolio,
            "benchmark_return": benchmark,
            "active_return": portfolio - benchmark,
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
        connection.register("risk_source", frame)
        try:
            connection.execute(
                "INSERT INTO portfolio_returns (portfolio_id, return_date, portfolio_return, "
                "benchmark_return, active_return, reporting_currency, result_type, "
                "weight_as_of_date, rebalancing_assumption, sample_mode, "
                "source_return_methodology_version, methodology_version) "
                "SELECT portfolio_id, return_date, portfolio_return, benchmark_return, "
                "active_return, reporting_currency, result_type, weight_as_of_date, "
                "rebalancing_assumption, sample_mode, source_return_methodology_version, "
                "methodology_version FROM risk_source"
            )
        finally:
            connection.unregister("risk_source")
    return path


def test_risk_pipeline_is_idempotent_and_lineage_complete(tmp_path: Path) -> None:
    path = _risk_database(tmp_path)
    first = generate_risk_analytics(path)
    second = generate_risk_analytics(path)

    assert first.portfolios_processed == 1
    assert first.drawdown_rows_inserted == 260
    assert first.rolling_metric_rows_inserted == 828
    assert first.var_rows_inserted == 8
    assert second.drawdown_rows_inserted == 0
    assert second.rolling_metric_rows_inserted == 0
    assert second.var_rows_inserted == 0

    with duckdb.connect(str(path)) as connection:
        lineage_errors = connection.execute(
            "SELECT COUNT(*) FROM vw_data_quality_checks "
            "WHERE check_name = 'UNCLASSIFIED_RISK_LINEAGE'"
        ).fetchone()
        var_reconciliation = connection.execute(
            "SELECT MIN(expected_shortfall_loss - var_loss), COUNT(*) "
            "FROM vw_var_estimates WHERE sample_mode = 'CORE'"
        ).fetchone()
        windows = connection.execute(
            "SELECT DISTINCT window_days FROM vw_rolling_risk ORDER BY window_days"
        ).fetchall()
        source_methods = connection.execute(
            "SELECT DISTINCT source_methodology_version FROM drawdowns"
        ).fetchall()
    assert lineage_errors == (0,)
    assert var_reconciliation is not None
    assert float(var_reconciliation[0]) >= 0
    assert int(var_reconciliation[1]) == 8
    assert windows == [(63,), (252,)]
    assert source_methods == [("performance_daily_constant_weight_core_v2",)]


def test_risk_revision_conflict_rolls_back(tmp_path: Path) -> None:
    path = _risk_database(tmp_path)
    generate_risk_analytics(path)
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "UPDATE rolling_metrics SET metric_value = metric_value + 0.01 "
            "WHERE metric_name = 'BETA' AND window_days = 63"
        )
        before = connection.execute("SELECT COUNT(*) FROM var_results").fetchone()
    with pytest.raises(ValueError, match="revision conflict"):
        generate_risk_analytics(path)
    with duckdb.connect(str(path)) as connection:
        after = connection.execute("SELECT COUNT(*) FROM var_results").fetchone()
    assert before == after


def test_risk_pipeline_rejects_unclassified_source_lineage(tmp_path: Path) -> None:
    path = _risk_database(tmp_path)
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "UPDATE portfolio_returns SET result_type = 'UNCLASSIFIED' "
            "WHERE portfolio_id = 'TEST_PORTFOLIO'"
        )
    with pytest.raises(ValueError, match="unclassified"):
        generate_risk_analytics(path)
