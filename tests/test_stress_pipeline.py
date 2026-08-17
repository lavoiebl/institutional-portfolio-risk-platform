"""Integration tests for governed stress persistence."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from institutional_portfolio.data_ingestion.pipeline import ASSET_UNIVERSE, METHODOLOGY_VERSION
from institutional_portfolio.database import build_database
from institutional_portfolio.portfolio_construction.loader import load_portfolio_specs
from institutional_portfolio.stress_testing import generate_stress_tests


def _stress_database(tmp_path: Path) -> Path:
    path = build_database(tmp_path / "stress.duckdb")
    dates = pd.bdate_range("2020-02-19", "2020-03-23").union(
        pd.bdate_range("2021-12-31", "2022-12-30")
    )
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
            values = 0.0001 * (asset_index + 1) + 0.002 * np.sin(
                np.arange(len(dates)) / (3 + asset_index)
            )
            rows.extend(
                (
                    asset.asset_id,
                    return_date.date(),
                    float(value),
                    "CAD",
                    "TEST",
                    METHODOLOGY_VERSION,
                    "run",
                    asset.asset_id == "CBIL",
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
    return path


def test_stress_pipeline_is_complete_reconciled_and_idempotent(tmp_path: Path) -> None:
    path = _stress_database(tmp_path)
    first = generate_stress_tests(path, date(2022, 12, 30))
    second = generate_stress_tests(path, date(2022, 12, 30))
    assert first.scenario_rows_inserted == 7
    assert first.assumption_rows_inserted == 40
    assert first.result_rows_inserted == 280
    assert second.scenario_rows_inserted == 0
    assert second.assumption_rows_inserted == 0
    assert second.result_rows_inserted == 0

    with duckdb.connect(str(path)) as connection:
        groups = connection.execute(
            "SELECT COUNT(*) FROM (SELECT scenario_id, portfolio_id, COUNT(*) AS rows, "
            "SUM(weight) AS weights, SUM(contribution) AS contributions, "
            "MAX(portfolio_impact) AS total FROM stress_results GROUP BY 1,2 "
            "HAVING rows != 8 OR ABS(weights-1)>0.000001 "
            "OR ABS(contributions-total)>0.00000001)"
        ).fetchone()
        modeled = connection.execute(
            "SELECT COUNT(*) FROM stress_results WHERE impact_type = 'MODELED_HISTORICAL_COMPONENT'"
        ).fetchone()
        quality = connection.execute(
            "SELECT COUNT(*) FROM vw_data_quality_checks WHERE check_name IN "
            "('STRESS_RESULT_RECONCILIATION', 'INVALID_STRESS_IMPACT_LINEAGE')"
        ).fetchone()
    assert groups == (0,)
    assert modeled == (10,)
    assert quality == (0,)


def test_stress_result_revision_conflict_rolls_back(tmp_path: Path) -> None:
    path = _stress_database(tmp_path)
    generate_stress_tests(path, date(2022, 12, 30))
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "UPDATE stress_results SET contribution = contribution + 0.01 "
            "WHERE scenario_id = 'EQUITY_BEAR_HYP' AND portfolio_id = 'POLICY_V1' "
            "AND asset_id = 'XIC'"
        )
        before = connection.execute("SELECT COUNT(*) FROM stress_results").fetchone()
    with pytest.raises(ValueError, match="revision conflict"):
        generate_stress_tests(path, date(2022, 12, 30))
    with duckdb.connect(str(path)) as connection:
        after = connection.execute("SELECT COUNT(*) FROM stress_results").fetchone()
    assert before == after
