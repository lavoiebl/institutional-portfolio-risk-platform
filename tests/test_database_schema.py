"""Integration tests for the initial DuckDB schema."""

from pathlib import Path

import duckdb
import pytest

from institutional_portfolio.database import build_database, resolve_database_path

REQUIRED_TABLES = {
    "asset_classes",
    "asset_valuations",
    "assets",
    "benchmark_weights",
    "daily_returns",
    "drawdowns",
    "portfolio_returns",
    "performance_metrics",
    "portfolio_weights",
    "portfolios",
    "powerbi_export_log",
    "prices",
    "reference_rates",
    "rebalance_rules",
    "rebalance_runs",
    "rebalance_trades",
    "risk_contributions",
    "risk_metrics",
    "rolling_metrics",
    "stress_assumptions",
    "stress_results",
    "stress_scenarios",
    "var_backtests",
    "var_backtest_summaries",
    "var_results",
}


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    """Build and return a fresh temporary database."""
    return build_database(tmp_path / "portfolio_test.duckdb")


def test_fresh_database_contains_all_required_tables(database_path: Path) -> None:
    """The builder creates every governed table in one call."""
    with duckdb.connect(str(database_path)) as connection:
        actual_tables = {
            row[0]
            for row in connection.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'main' AND table_type = 'BASE TABLE'"
            ).fetchall()
        }

    assert actual_tables == REQUIRED_TABLES


def test_duplicate_natural_key_is_rejected(database_path: Path) -> None:
    """A provider symbol cannot identify two assets."""
    with duckdb.connect(str(database_path)) as connection:
        connection.execute("INSERT INTO asset_classes VALUES ('EQ', 'Equity', NULL, DEFAULT)")
        connection.execute(
            "INSERT INTO assets "
            "(asset_id, ticker, asset_name, asset_class_id, trading_currency, provider, "
            "provider_symbol) VALUES ('A1', 'AAA', 'Asset A', 'EQ', 'CAD', 'TEST', 'AAA')"
        )

        with pytest.raises(duckdb.ConstraintException):
            connection.execute(
                "INSERT INTO assets "
                "(asset_id, ticker, asset_name, asset_class_id, trading_currency, provider, "
                "provider_symbol) VALUES ('A2', 'AAA2', 'Asset B', 'EQ', 'CAD', 'TEST', 'AAA')"
            )


def test_orphaned_foreign_key_is_rejected(database_path: Path) -> None:
    """A price cannot be stored for an asset that does not exist."""
    with duckdb.connect(str(database_path)) as connection:
        with pytest.raises(duckdb.ConstraintException):
            connection.execute(
                "INSERT INTO prices "
                "(asset_id, price_date, adjusted_close, currency, source_run_id) "
                "VALUES ('MISSING', DATE '2026-01-02', 100.0, 'CAD', 'RUN-1')"
            )


def test_resolve_database_path_requires_an_existing_file(database_path: Path) -> None:
    assert resolve_database_path(database_path) == database_path.resolve()
    with pytest.raises(FileNotFoundError, match="Database not found"):
        resolve_database_path(database_path.with_name("missing.duckdb"))


def test_powerbi_export_lineage_columns_exist(database_path: Path) -> None:
    """Fresh databases include checksum and as-of lineage for governed exports."""
    with duckdb.connect(str(database_path)) as connection:
        columns = {
            str(row[0])
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'powerbi_export_log'"
            ).fetchall()
        }
    assert {"source_relation", "column_count", "content_sha256", "as_of_date"} <= columns
