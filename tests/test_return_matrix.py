"""DuckDB return-matrix extraction tests for optimization samples."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
import pytest

from institutional_portfolio.data_ingestion.pipeline import METHODOLOGY_VERSION
from institutional_portfolio.database import build_database
from institutional_portfolio.portfolio_construction.returns import load_return_matrix


def _database_with_returns(tmp_path: Path) -> Path:
    path = tmp_path / "returns.duckdb"
    build_database(path)
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "INSERT INTO asset_classes (asset_class_id, name) VALUES ('EQ', 'Equity')"
        )
        connection.execute(
            "INSERT INTO assets (asset_id, ticker, asset_name, asset_class_id, "
            "trading_currency, provider, provider_symbol) VALUES "
            "('A', 'A', 'Asset A', 'EQ', 'CAD', 'TEST', 'A'), "
            "('B', 'B', 'Asset B', 'EQ', 'CAD', 'TEST', 'B')"
        )
        rows = [
            ("A", "2020-01-02", 0.01, False),
            ("B", "2020-01-02", 0.02, True),
            ("A", "2020-01-03", 0.03, False),
            ("B", "2020-01-03", 0.04, False),
            ("A", "2020-01-06", 0.05, False),
            ("B", "2020-01-06", 0.06, False),
            ("A", "2020-01-07", 0.07, False),
            ("B", "2020-01-07", 0.08, False),
        ]
        connection.executemany(
            "INSERT INTO daily_returns (asset_id, return_date, daily_return, "
            "reporting_currency, return_source, is_model_estimate, methodology_version, "
            "source_run_id) VALUES (?, ?, ?, 'CAD', 'TEST', ?, ?, 'run')",
            [(*row, METHODOLOGY_VERSION) for row in rows],
        )
    return path


def test_return_matrix_enforces_as_of_date_and_common_calendar(tmp_path: Path) -> None:
    path = _database_with_returns(tmp_path)
    result = load_return_matrix(path, ("A", "B"), date(2020, 1, 6))
    assert result.common_observations == 3
    assert result.frame.index.max().date() == date(2020, 1, 6)
    assert list(result.frame.columns) == ["A", "B"]
    assert result.modeled_rows_excluded == 0


def test_all_observed_sample_excludes_modeled_dates_with_audit_count(
    tmp_path: Path,
) -> None:
    path = _database_with_returns(tmp_path)
    result = load_return_matrix(path, ("A", "B"), date(2020, 1, 7), sample_mode="ALL_OBSERVED")
    assert result.modeled_rows_excluded == 1
    assert result.common_observations == 3
    assert result.incomplete_dates_dropped == 1
    assert date(2020, 1, 2) not in {value.date() for value in result.frame.index}


def test_return_matrix_rejects_missing_assets(tmp_path: Path) -> None:
    path = _database_with_returns(tmp_path)
    with pytest.raises(ValueError, match="missing assets.*C"):
        load_return_matrix(path, ("A", "C"), date(2020, 1, 7))


def test_return_matrix_rejects_incomplete_interior_calendar_date(tmp_path: Path) -> None:
    """A synchronized return gap cannot be silently removed after ingestion."""
    path = _database_with_returns(tmp_path)
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "DELETE FROM daily_returns WHERE asset_id = 'B' AND return_date = DATE '2020-01-06'"
        )

    with pytest.raises(ValueError, match="incomplete interior date.*2020-01-06"):
        load_return_matrix(path, ("A", "B"), date(2020, 1, 7))
