"""Integration tests for governed reporting and data-quality views."""

from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from institutional_portfolio.database import build_database

REQUIRED_VIEWS = {
    "vw_asset_class_exposures",
    "vw_data_quality_checks",
    "vw_drawdowns",
    "vw_monthly_returns",
    "vw_portfolio_vs_benchmark",
    "vw_performance_metrics",
    "vw_portfolio_weights",
    "vw_rebalance_trades",
    "vw_rebalance_runs",
    "vw_risk_contributions",
    "vw_risk_contribution_by_asset_class",
    "vw_risk_metrics",
    "vw_rolling_risk",
    "vw_stress_test_results",
    "vw_var_breaches",
    "vw_var_backtest_summary",
    "vw_var_estimates",
}


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    """Build and return a fresh database containing governed views."""
    return build_database(tmp_path / "reporting_test.duckdb")


def _seed_synthetic_data(connection: duckdb.DuckDBPyConnection) -> None:
    """Insert a small fixture with intentional, permitted quality defects."""
    connection.execute(
        "INSERT INTO asset_classes (asset_class_id, name) VALUES "
        "('EQ', 'Equity'), ('FI', 'Fixed Income')"
    )
    connection.execute(
        "INSERT INTO assets "
        "(asset_id, ticker, asset_name, asset_class_id, trading_currency, provider, "
        "provider_symbol) VALUES "
        "('EQ1', 'EQ1', 'Equity One', 'EQ', 'CAD', 'TEST', 'EQ1'), "
        "('FI1', 'FI1', 'Bond One', 'FI', 'CAD', 'TEST', 'FI1')"
    )
    connection.execute(
        "INSERT INTO portfolios "
        "(portfolio_id, portfolio_name, version, construction_method, base_currency, "
        "methodology_version) VALUES "
        "('BM', 'Benchmark', '1', '60/40', 'CAD', 'M1')"
    )
    connection.execute(
        "INSERT INTO portfolios "
        "(portfolio_id, portfolio_name, version, construction_method, "
        "benchmark_portfolio_id, base_currency, methodology_version) VALUES "
        "('P1', 'Policy', '1', 'POLICY', 'BM', 'CAD', 'M1')"
    )
    connection.execute(
        "INSERT INTO prices "
        "(asset_id, price_date, adjusted_close, currency, source_run_id) VALUES "
        "('EQ1', DATE '2026-01-10', 100, 'CAD', 'RUN1'), "
        "('FI1', DATE '2026-01-01', 100, 'CAD', 'RUN1')"
    )
    connection.execute(
        "INSERT INTO daily_returns "
        "(asset_id, return_date, daily_return, reporting_currency, methodology_version, "
        "source_run_id) VALUES "
        "('EQ1', DATE '2026-01-10', 0.30, 'CAD', 'M1', 'RUN1'), "
        "('FI1', DATE '2026-01-02', 0.01, 'CAD', 'M1', 'RUN1')"
    )
    connection.execute(
        "INSERT INTO portfolio_weights "
        "(portfolio_id, effective_date, asset_id, weight, weight_type, methodology_version) "
        "VALUES ('P1', DATE '2026-01-10', 'EQ1', 0.60, 'TARGET', 'M1')"
    )
    connection.execute(
        "INSERT INTO portfolio_returns "
        "(portfolio_id, return_date, portfolio_return, reporting_currency, methodology_version) "
        "VALUES ('P1', DATE '2026-01-10', 0.01, 'CAD', 'M1')"
    )


def test_views_build_on_empty_schema(database_path: Path) -> None:
    """Every required view exists and can be queried before data is loaded."""
    with duckdb.connect(str(database_path)) as connection:
        actual_views = {
            row[0]
            for row in connection.execute(
                "SELECT table_name FROM information_schema.views WHERE table_schema = 'main'"
            ).fetchall()
        }
        for view_name in REQUIRED_VIEWS:
            connection.execute(f'SELECT * FROM "{view_name}" LIMIT 0')

    assert REQUIRED_VIEWS <= actual_views


def test_reporting_views_return_synthetic_data(database_path: Path) -> None:
    """Core reporting views expose joined and aggregated fixture data."""
    with duckdb.connect(str(database_path)) as connection:
        _seed_synthetic_data(connection)
        weight_row = connection.execute(
            "SELECT portfolio_name, ticker, weight FROM vw_portfolio_weights"
        ).fetchone()
        exposure_row = connection.execute(
            "SELECT asset_class_name, asset_class_weight FROM vw_asset_class_exposures"
        ).fetchone()
        monthly_row = connection.execute(
            "SELECT portfolio_return FROM vw_monthly_returns"
        ).fetchone()

    assert weight_row == ("Policy", "EQ1", Decimal("0.6000000000"))
    assert exposure_row == ("Equity", Decimal("0.6000000000"))
    assert monthly_row == (Decimal("0.0100000000"),)


def test_seeded_defects_have_expected_severity(database_path: Path) -> None:
    """Permitted defects appear with governed ERROR and WARNING labels."""
    with duckdb.connect(str(database_path)) as connection:
        _seed_synthetic_data(connection)
        results = dict(
            connection.execute("SELECT check_name, severity FROM vw_data_quality_checks").fetchall()
        )

    assert results["PORTFOLIO_WEIGHT_TOTAL"] == "ERROR"
    assert results["RETURN_PRICE_DATE_ALIGNMENT"] == "ERROR"
    assert results["MISSING_BENCHMARK_REPORTING"] == "ERROR"
    assert results["STALE_PRICE_OBSERVATION"] == "WARNING"
    assert results["EXTREME_DAILY_RETURN"] == "WARNING"
