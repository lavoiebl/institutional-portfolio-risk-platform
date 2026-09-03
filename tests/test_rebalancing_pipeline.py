"""Integration tests for governed rebalancing persistence."""

from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from institutional_portfolio.data_ingestion.pipeline import ASSET_UNIVERSE, METHODOLOGY_VERSION
from institutional_portfolio.database import build_database
from institutional_portfolio.portfolio_construction.loader import load_portfolio_specs
from institutional_portfolio.rebalancing import generate_rebalance_recommendations
from institutional_portfolio.rebalancing.pipeline import _select_drift_window


def _rebalance_database(tmp_path: Path) -> tuple[Path, pd.Timestamp]:
    path = build_database(tmp_path / "rebalance.duckdb")
    dates = pd.bdate_range("2024-01-02", periods=504)
    rows: list[tuple[object, ...]] = []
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
            values = 0.001 * np.sin(np.arange(len(dates)) / (3.0 + asset_index))
            values += 0.00005 * (asset_index + 1)
            if asset.asset_id == "XIC":
                values[-252:] += 0.0015
            rows.extend(
                (
                    asset.asset_id,
                    return_date.date(),
                    float(value),
                    "CAD",
                    "TEST",
                    METHODOLOGY_VERSION,
                    "run",
                    False,
                )
                for return_date, value in zip(dates, values, strict=True)
            )
        connection.executemany(
            "INSERT INTO daily_returns (asset_id, return_date, daily_return, "
            "reporting_currency, return_source, methodology_version, source_run_id, "
            "is_model_estimate) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    load_portfolio_specs(path)
    return path, dates[-1]


@pytest.mark.parametrize(("observations", "expected_count"), [(10, 10), (252, 252), (253, 252)])
def test_drift_window_records_the_correct_assumed_reset(
    observations: int, expected_count: int
) -> None:
    dates = pd.bdate_range("2024-01-02", periods=observations)
    frame = pd.DataFrame({"XIC": np.zeros(observations)}, index=dates)
    effective_date = (dates[0] - pd.offsets.BDay(1)).date()

    selected = _select_drift_window(frame, effective_date)

    assert selected is not None
    drift_returns, assumed_reset_date = selected
    assert len(drift_returns) == expected_count
    assert drift_returns.index[0] == dates[-expected_count]
    assert assumed_reset_date == (dates[0].date() if observations > 252 else effective_date)


def test_pipeline_is_complete_reconciled_and_idempotent(tmp_path: Path) -> None:
    path, as_of = _rebalance_database(tmp_path)
    dates = pd.bdate_range("2024-01-02", periods=504)
    first = generate_rebalance_recommendations(path, as_of.date())
    second = generate_rebalance_recommendations(path, as_of.date())
    assert first.rule_rows_inserted == 40
    assert first.portfolios_processed == 2
    assert first.run_rows_inserted == 2
    assert first.trade_rows_inserted == 16
    assert first.rebalance_recommendations > 0
    assert second.rule_rows_inserted == 0
    assert second.run_rows_inserted == 0
    assert second.trade_rows_inserted == 0

    with duckdb.connect(str(path)) as connection:
        quality = connection.execute(
            "SELECT COUNT(*) FROM vw_data_quality_checks WHERE check_name LIKE '%REBALANCE%'"
        ).fetchone()
        rows = connection.execute(
            "SELECT COUNT(*), SUM(CASE WHEN breach_flag THEN 1 ELSE 0 END), "
            "SUM(estimated_cost) FROM vw_rebalance_trades"
        ).fetchone()
        invalid_effective_dates = connection.execute(
            "SELECT COUNT(*) FROM rebalance_runs "
            "WHERE drift_return_start_date <= assumed_reset_date "
            "OR assumed_reset_date < weight_as_of_date"
        ).fetchone()
        lineage = connection.execute(
            "SELECT DISTINCT assumed_reset_date, drift_return_start_date, "
            "drift_observation_count, drift_method FROM rebalance_runs"
        ).fetchall()
    assert quality == (0,)
    assert rows is not None and rows[0] == 16 and rows[1] > 0 and rows[2] > 0
    assert invalid_effective_dates == (0,)
    assert lineage == [
        (
            dates[-253].date(),
            dates[-252].date(),
            252,
            "BUY_AND_HOLD_TARGET_WEIGHTS_TRAILING_252_INTERVALS_ASSUMED_RESET",
        )
    ]


def test_trade_revision_conflict_rolls_back(tmp_path: Path) -> None:
    path, as_of = _rebalance_database(tmp_path)
    generate_rebalance_recommendations(path, as_of.date())
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "UPDATE rebalance_trades SET estimated_cost = estimated_cost + 0.01 "
            "WHERE asset_id = 'XIC'"
        )
        before = connection.execute("SELECT COUNT(*) FROM rebalance_trades").fetchone()
    with pytest.raises(ValueError, match="revision conflict"):
        generate_rebalance_recommendations(path, as_of.date())
    with duckdb.connect(str(path)) as connection:
        after = connection.execute("SELECT COUNT(*) FROM rebalance_trades").fetchone()
    assert before == after


def test_quality_view_rejects_incorrect_assumed_reset_lineage(tmp_path: Path) -> None:
    path, as_of = _rebalance_database(tmp_path)
    generate_rebalance_recommendations(path, as_of.date())
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "UPDATE rebalance_runs SET assumed_reset_date = weight_as_of_date "
            "WHERE portfolio_id = 'BENCHMARK_60_40_V1'"
        )
        errors = connection.execute(
            "SELECT COUNT(*) FROM vw_data_quality_checks "
            "WHERE check_name = 'INVALID_REBALANCE_EFFECTIVE_DATE'"
        ).fetchone()
    assert errors == (1,)
