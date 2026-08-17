"""Integration tests for governed risk-contribution persistence."""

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
from institutional_portfolio.risk import generate_risk_contributions


def _contribution_database(tmp_path: Path) -> Path:
    path = build_database(tmp_path / "contribution.duckdb")
    dates = pd.bdate_range("2024-01-02", periods=510)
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
            values = (
                0.0001 * (asset_index + 1)
                + 0.002 * np.sin(np.arange(len(dates)) / (4 + asset_index))
                + 0.001 * np.cos(np.arange(len(dates)) / (7 + asset_index))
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
    return path


def test_contribution_pipeline_reconciles_and_is_idempotent(tmp_path: Path) -> None:
    path = _contribution_database(tmp_path)
    as_of = date(2025, 12, 15)
    first = generate_risk_contributions(path, as_of)
    second = generate_risk_contributions(path, as_of)
    assert first.rows_inserted == 40
    assert first.portfolios_processed == 5
    assert first.robustness_max_covariance_difference == pytest.approx(0.0)
    assert second.rows_inserted == 0

    with duckdb.connect(str(path)) as connection:
        counts = connection.execute(
            "SELECT portfolio_id, COUNT(*) FROM risk_contributions GROUP BY portfolio_id"
        ).fetchall()
        reconciliation = connection.execute(
            "SELECT MAX(ABS(component_total - portfolio_volatility)), "
            "MAX(ABS(pct_total - 1)), MAX(ABS(weight_total - 1)) FROM ("
            "SELECT portfolio_id, SUM(component_contribution) AS component_total, "
            "SUM(pct_contribution) AS pct_total, SUM(weight) AS weight_total, "
            "MAX(portfolio_volatility) AS portfolio_volatility FROM risk_contributions "
            "GROUP BY portfolio_id)"
        ).fetchone()
        quality = connection.execute(
            "SELECT COUNT(*) FROM vw_data_quality_checks WHERE check_name IN "
            "('RISK_CONTRIBUTION_RECONCILIATION', 'UNCLASSIFIED_CONTRIBUTION_LINEAGE')"
        ).fetchone()
    assert sorted(count for _, count in counts) == [8, 8, 8, 8, 8]
    assert reconciliation is not None
    assert all(float(value) <= 1e-8 for value in reconciliation)
    assert quality == (0,)


def test_contribution_revision_conflict_rolls_back(tmp_path: Path) -> None:
    path = _contribution_database(tmp_path)
    as_of = date(2025, 12, 15)
    generate_risk_contributions(path, as_of)
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "UPDATE risk_contributions SET pct_contribution = pct_contribution + 0.01 "
            "WHERE portfolio_id = 'POLICY_V1' AND asset_id = 'XIC'"
        )
    with pytest.raises(ValueError, match="revision conflict"):
        generate_risk_contributions(path, as_of)
