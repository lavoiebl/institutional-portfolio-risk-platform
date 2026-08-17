"""Tests for deterministic, quality-gated Power BI exports."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

import duckdb
import pytest

from institutional_portfolio.database import build_database
from institutional_portfolio.reporting.powerbi import (
    POWERBI_EXPORT_CONTRACTS,
    ExportContract,
    export_powerbi_datasets,
)

AS_OF = date(2026, 7, 17)
TEST_CONTRACTS = (
    ExportContract(
        name="dim_portfolios_test",
        source_relation="portfolios",
        query="SELECT portfolio_id, portfolio_name, base_currency FROM portfolios",
        columns=("portfolio_id", "portfolio_name", "base_currency"),
        business_key=("portfolio_id",),
        order_by=("portfolio_id",),
    ),
    ExportContract(
        name="fact_allocations_test",
        source_relation="portfolio_weights",
        query=("SELECT portfolio_id, effective_date, asset_id, weight FROM portfolio_weights"),
        columns=("portfolio_id", "effective_date", "asset_id", "weight"),
        business_key=("portfolio_id", "effective_date", "asset_id"),
        order_by=("portfolio_id", "effective_date", "asset_id"),
    ),
)


def _export_database(tmp_path: Path, *, invalid_weight: bool = False) -> Path:
    path = build_database(tmp_path / "powerbi.duckdb")
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            "INSERT INTO asset_classes (asset_class_id, name) VALUES ('EQ', 'Equity')"
        )
        connection.execute(
            "INSERT INTO assets (asset_id, ticker, asset_name, asset_class_id, "
            "trading_currency, provider, provider_symbol) VALUES "
            "('EQ1', 'EQ1', 'Equity One', 'EQ', 'CAD', 'TEST', 'EQ1')"
        )
        connection.execute(
            "INSERT INTO portfolios (portfolio_id, portfolio_name, version, "
            "construction_method, base_currency, methodology_version) VALUES "
            "('P1', 'Portfolio One', '1', 'STATIC', 'CAD', 'M1')"
        )
        connection.execute(
            "INSERT INTO portfolio_weights (portfolio_id, effective_date, asset_id, "
            "weight, weight_type, methodology_version) VALUES "
            "('P1', DATE '2026-07-17', 'EQ1', ?, 'TARGET', 'M1')",
            [0.5 if invalid_weight else 1.0],
        )
    return path


def test_exports_are_deterministic_logged_and_idempotent(tmp_path: Path) -> None:
    path = _export_database(tmp_path)
    output = tmp_path / "exports"
    first = export_powerbi_datasets(path, output, AS_OF, contracts=TEST_CONTRACTS)
    hashes = {
        csv.name: hashlib.sha256(csv.read_bytes()).hexdigest() for csv in output.glob("*.csv")
    }
    second = export_powerbi_datasets(path, output, AS_OF, contracts=TEST_CONTRACTS)
    assert first.datasets_exported == 2
    assert first.total_rows == 2
    assert first.log_rows_inserted == 2
    assert first.quality_status == "PASS"
    assert second.log_rows_inserted == 0
    assert hashes == {
        csv.name: hashlib.sha256(csv.read_bytes()).hexdigest() for csv in output.glob("*.csv")
    }
    manifest = json.loads((output / "powerbi_export_manifest.json").read_text())
    assert manifest["as_of_date"] == "2026-07-17"
    assert len(manifest["datasets"]) == 2
    with duckdb.connect(str(path)) as connection:
        logged = connection.execute(
            "SELECT COUNT(*), COUNT(DISTINCT content_sha256) FROM powerbi_export_log"
        ).fetchone()
    assert logged == (2, 2)


def test_quality_errors_block_files_and_logs(tmp_path: Path) -> None:
    path = _export_database(tmp_path, invalid_weight=True)
    output = tmp_path / "exports"
    with pytest.raises(ValueError, match="blocked by 1 governed data-quality errors"):
        export_powerbi_datasets(path, output, AS_OF, contracts=TEST_CONTRACTS)
    assert not list(output.glob("*.csv"))
    with duckdb.connect(str(path)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM powerbi_export_log").fetchone() == (0,)


def test_duplicate_business_keys_fail_before_writing(tmp_path: Path) -> None:
    path = _export_database(tmp_path)
    duplicate_contract = ExportContract(
        name="duplicate_test",
        source_relation="portfolios",
        query=(
            "SELECT portfolio_id, portfolio_name FROM portfolios "
            "CROSS JOIN (VALUES (1), (2)) AS copies(copy_id)"
        ),
        columns=("portfolio_id", "portfolio_name"),
        business_key=("portfolio_id",),
        order_by=("portfolio_id",),
    )
    with pytest.raises(ValueError, match="Duplicate or null business keys"):
        export_powerbi_datasets(path, tmp_path / "exports", AS_OF, contracts=(duplicate_contract,))


def test_changed_source_rejects_same_run_revision(tmp_path: Path) -> None:
    path = _export_database(tmp_path)
    output = tmp_path / "exports"
    export_powerbi_datasets(path, output, AS_OF, contracts=TEST_CONTRACTS)
    original = (output / "fact_allocations_test.csv").read_bytes()
    with duckdb.connect(str(path)) as connection:
        connection.execute("BEGIN TRANSACTION")
        connection.execute("DELETE FROM portfolio_weights WHERE portfolio_id = 'P1'")
        connection.execute(
            "INSERT INTO portfolio_weights (portfolio_id, effective_date, asset_id, "
            "weight, weight_type, methodology_version) VALUES "
            "('P1', DATE '2026-07-16', 'EQ1', 1.0, 'TARGET', 'M1')"
        )
        connection.execute("COMMIT")
    with pytest.raises(ValueError, match="revision conflict"):
        export_powerbi_datasets(path, output, AS_OF, contracts=TEST_CONTRACTS)
    assert (output / "fact_allocations_test.csv").read_bytes() == original


def test_default_contract_names_and_keys_are_unique() -> None:
    assert len(POWERBI_EXPORT_CONTRACTS) == 17
    assert len({contract.name for contract in POWERBI_EXPORT_CONTRACTS}) == 17
    assert all(contract.columns and contract.business_key for contract in POWERBI_EXPORT_CONTRACTS)
