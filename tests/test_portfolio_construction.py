"""Constraint, persistence, and reporting tests for strategic portfolios."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from institutional_portfolio.data_ingestion.pipeline import ASSET_UNIVERSE
from institutional_portfolio.database import build_database
from institutional_portfolio.portfolio_construction.definitions import (
    BENCHMARK_60_40,
    BENCHMARK_PORTFOLIO_ID,
    CORE_STATIC_PORTFOLIOS,
    MINIMUM_VOLATILITY_PORTFOLIO,
    MINIMUM_VOLATILITY_PORTFOLIO_ID,
    POLICY_PORTFOLIO,
    POLICY_PORTFOLIO_ID,
    RISK_PARITY_PORTFOLIO,
    RISK_PARITY_PORTFOLIO_ID,
    STRESS_RESILIENT_PORTFOLIO_ID,
)
from institutional_portfolio.portfolio_construction.loader import load_portfolio_specs
from institutional_portfolio.portfolio_construction.models import Allocation, PortfolioSpec
from institutional_portfolio.portfolio_construction.validation import (
    WEIGHT_TOLERANCE,
    validate_portfolio_set,
    validate_portfolio_spec,
)

KNOWN_ASSETS = {asset.asset_id for asset in ASSET_UNIVERSE}


def _weight_map(portfolio_id: str) -> dict[str, Decimal]:
    spec = next(spec for spec in CORE_STATIC_PORTFOLIOS if spec.portfolio_id == portfolio_id)
    return {allocation.asset_id: allocation.weight for allocation in spec.allocations}


def _seed_assets(database_path: Path) -> None:
    with duckdb.connect(str(database_path)) as connection:
        for asset in ASSET_UNIVERSE:
            connection.execute(
                "INSERT INTO asset_classes (asset_class_id, name) VALUES (?, ?) "
                "ON CONFLICT DO NOTHING",
                [asset.asset_class_id, asset.asset_class_name],
            )
            connection.execute(
                "INSERT INTO assets (asset_id, ticker, asset_name, asset_class_id, "
                "trading_currency, provider, provider_symbol) VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    asset.asset_id,
                    asset.ticker,
                    asset.asset_name,
                    asset.asset_class_id,
                    asset.trading_currency,
                    "TEST",
                    asset.ticker,
                ],
            )


def _prepared_database(tmp_path: Path) -> Path:
    database_path = tmp_path / "portfolio.duckdb"
    build_database(database_path)
    _seed_assets(database_path)
    return database_path


def test_canonical_policy_and_benchmark_definitions_are_exact() -> None:
    assert _weight_map(POLICY_PORTFOLIO_ID) == {
        "XIC": Decimal("0.20"),
        "VTI": Decimal("0.20"),
        "XEF": Decimal("0.15"),
        "ZAG": Decimal("0.20"),
        "BND": Decimal("0.10"),
        "CGL": Decimal("0.05"),
        "XRE": Decimal("0.05"),
        "CBIL": Decimal("0.05"),
    }
    assert _weight_map(BENCHMARK_PORTFOLIO_ID) == {
        "XIC": Decimal("0.20"),
        "VTI": Decimal("0.25"),
        "XEF": Decimal("0.15"),
        "ZAG": Decimal("0.30"),
        "BND": Decimal("0.10"),
    }
    assert POLICY_PORTFOLIO.benchmark_portfolio_id == BENCHMARK_PORTFOLIO_ID
    assert POLICY_PORTFOLIO.base_currency == BENCHMARK_60_40.base_currency == "CAD"
    assert sum(_weight_map(POLICY_PORTFOLIO_ID).values()) == Decimal("1.00")
    assert sum(_weight_map(BENCHMARK_PORTFOLIO_ID).values()) == Decimal("1.00")


def test_canonical_constraints_validate_and_reconcile_groups() -> None:
    validate_portfolio_set(CORE_STATIC_PORTFOLIOS, KNOWN_ASSETS)
    policy = _weight_map(POLICY_PORTFOLIO_ID)
    benchmark = _weight_map(BENCHMARK_PORTFOLIO_ID)
    assert sum(policy[asset] for asset in ("XIC", "VTI", "XEF")) == Decimal("0.55")
    assert sum(policy[asset] for asset in ("ZAG", "BND")) == Decimal("0.30")
    assert sum(benchmark[asset] for asset in ("XIC", "VTI", "XEF")) == Decimal("0.60")
    assert sum(benchmark[asset] for asset in ("ZAG", "BND")) == Decimal("0.40")


def test_optimized_portfolio_definitions_are_exact_and_fully_invested() -> None:
    assert RISK_PARITY_PORTFOLIO.version == "2.0"
    assert MINIMUM_VOLATILITY_PORTFOLIO.version == "2.0"
    assert RISK_PARITY_PORTFOLIO.methodology_version == "portfolio_optimization_504d_diag25_v2"
    assert (
        MINIMUM_VOLATILITY_PORTFOLIO.methodology_version
        == "portfolio_optimization_504d_diag25_v2"
    )
    assert _weight_map(RISK_PARITY_PORTFOLIO_ID) == {
        "XIC": Decimal("0.0940"),
        "VTI": Decimal("0.0757"),
        "XEF": Decimal("0.0853"),
        "ZAG": Decimal("0.3243"),
        "BND": Decimal("0.2360"),
        "CGL": Decimal("0.0755"),
        "XRE": Decimal("0.1090"),
        "CBIL": Decimal("0.0002"),
    }
    assert _weight_map(MINIMUM_VOLATILITY_PORTFOLIO_ID) == {
        "XIC": Decimal("0.1480"),
        "VTI": Decimal("0.0500"),
        "XEF": Decimal("0.0520"),
        "ZAG": Decimal("0.4000"),
        "BND": Decimal("0.2000"),
        "CGL": Decimal("0.0092"),
        "XRE": Decimal("0.0408"),
        "CBIL": Decimal("0.1000"),
    }
    assert sum(_weight_map(RISK_PARITY_PORTFOLIO_ID).values()) == Decimal("1.0000")
    assert sum(_weight_map(MINIMUM_VOLATILITY_PORTFOLIO_ID).values()) == Decimal("1.0000")


def test_stress_resilient_definition_is_exact_and_distinct() -> None:
    weights = _weight_map(STRESS_RESILIENT_PORTFOLIO_ID)
    assert weights == {
        "XIC": Decimal("0.12"),
        "VTI": Decimal("0.13"),
        "XEF": Decimal("0.10"),
        "ZAG": Decimal("0.25"),
        "BND": Decimal("0.10"),
        "CGL": Decimal("0.15"),
        "XRE": Decimal("0.05"),
        "CBIL": Decimal("0.10"),
    }
    assert sum(weights.values()) == Decimal("1.00")
    assert weights != _weight_map(POLICY_PORTFOLIO_ID)
    assert weights != _weight_map(RISK_PARITY_PORTFOLIO_ID)
    assert weights != _weight_map(MINIMUM_VOLATILITY_PORTFOLIO_ID)


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        (
            replace(
                POLICY_PORTFOLIO,
                allocations=POLICY_PORTFOLIO.allocations + (Allocation("XIC", Decimal("0.01")),),
            ),
            "Duplicate allocations",
        ),
        (
            replace(
                POLICY_PORTFOLIO,
                allocations=POLICY_PORTFOLIO.allocations[:-1]
                + (Allocation("UNKNOWN", Decimal("0.05")),),
            ),
            "Unknown assets",
        ),
        (
            replace(POLICY_PORTFOLIO, allocations=POLICY_PORTFOLIO.allocations[:-1]),
            "Missing required assets",
        ),
        (
            replace(
                POLICY_PORTFOLIO,
                allocations=(Allocation("XIC", Decimal("-0.01")),)
                + POLICY_PORTFOLIO.allocations[1:],
            ),
            "Invalid stored weight",
        ),
        (
            replace(
                POLICY_PORTFOLIO,
                allocations=(Allocation("XIC", Decimal("0.31")),)
                + POLICY_PORTFOLIO.allocations[1:],
            ),
            "weights total",
        ),
    ],
)
def test_invalid_allocations_are_rejected_without_normalization(
    spec: PortfolioSpec, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        validate_portfolio_spec(spec, KNOWN_ASSETS)


def test_weight_tolerance_is_explicit() -> None:
    within = replace(
        POLICY_PORTFOLIO,
        allocations=(Allocation("XIC", Decimal("0.200001")),) + POLICY_PORTFOLIO.allocations[1:],
    )
    validate_portfolio_spec(within, KNOWN_ASSETS)
    outside = replace(
        POLICY_PORTFOLIO,
        allocations=(Allocation("XIC", Decimal("0.2000011")),) + POLICY_PORTFOLIO.allocations[1:],
    )
    with pytest.raises(ValueError, match="weights total"):
        validate_portfolio_spec(outside, KNOWN_ASSETS, WEIGHT_TOLERANCE)


def test_benchmark_relationships_reject_missing_self_and_cycles() -> None:
    with pytest.raises(ValueError, match="Missing benchmark"):
        validate_portfolio_set((POLICY_PORTFOLIO,), KNOWN_ASSETS)
    self_reference = replace(BENCHMARK_60_40, benchmark_portfolio_id=BENCHMARK_PORTFOLIO_ID)
    with pytest.raises(ValueError, match="cannot benchmark itself"):
        validate_portfolio_set((self_reference,), KNOWN_ASSETS)
    cycle = replace(BENCHMARK_60_40, benchmark_portfolio_id=POLICY_PORTFOLIO_ID)
    with pytest.raises(ValueError, match="Cyclic benchmark"):
        validate_portfolio_set((cycle, POLICY_PORTFOLIO), KNOWN_ASSETS)


def test_loader_is_atomic_idempotent_and_reporting_ready(tmp_path: Path) -> None:
    database_path = _prepared_database(tmp_path)
    first = load_portfolio_specs(database_path)
    second = load_portfolio_specs(database_path)
    assert (first.portfolios_inserted, first.portfolio_weights_inserted) == (5, 37)
    assert first.benchmark_weights_inserted == 5
    assert (second.portfolios_inserted, second.portfolio_weights_inserted) == (0, 0)
    assert second.benchmark_weights_inserted == 0

    with duckdb.connect(str(database_path)) as connection:
        link = connection.execute(
            "SELECT benchmark_portfolio_id FROM portfolios WHERE portfolio_id = ?",
            [POLICY_PORTFOLIO_ID],
        ).fetchone()
        totals = connection.execute(
            "SELECT portfolio_id, SUM(weight) FROM vw_portfolio_weights "
            "GROUP BY portfolio_id ORDER BY portfolio_id"
        ).fetchall()
        quality_count = connection.execute("SELECT COUNT(*) FROM vw_data_quality_checks").fetchone()
    assert link == (BENCHMARK_PORTFOLIO_ID,)
    assert totals == [
        (BENCHMARK_PORTFOLIO_ID, Decimal("1.0000000000")),
        (MINIMUM_VOLATILITY_PORTFOLIO_ID, Decimal("1.0000000000")),
        (POLICY_PORTFOLIO_ID, Decimal("1.0000000000")),
        (RISK_PARITY_PORTFOLIO_ID, Decimal("1.0000000000")),
        (STRESS_RESILIENT_PORTFOLIO_ID, Decimal("1.0000000000")),
    ]
    assert quality_count == (0,)


def test_revision_conflict_rolls_back_entire_load(tmp_path: Path) -> None:
    database_path = _prepared_database(tmp_path)
    load_portfolio_specs(database_path)
    tentative_portfolio = replace(
        BENCHMARK_60_40,
        portfolio_id="TENTATIVE_V1",
        portfolio_name="Tentative Portfolio",
    )
    changed_policy = replace(
        POLICY_PORTFOLIO,
        allocations=(
            Allocation("XIC", Decimal("0.21")),
            Allocation("VTI", Decimal("0.19")),
        )
        + POLICY_PORTFOLIO.allocations[2:],
    )
    with pytest.raises(ValueError, match="revision conflict"):
        load_portfolio_specs(database_path, (tentative_portfolio, BENCHMARK_60_40, changed_policy))
    with duckdb.connect(str(database_path)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM portfolios").fetchone() == (5,)
        assert connection.execute("SELECT COUNT(*) FROM portfolio_weights").fetchone() == (37,)
        assert connection.execute(
            "SELECT COUNT(*) FROM portfolios WHERE portfolio_id = 'TENTATIVE_V1'"
        ).fetchone() == (0,)


def test_inactive_asset_blocks_load(tmp_path: Path) -> None:
    database_path = _prepared_database(tmp_path)
    with duckdb.connect(str(database_path)) as connection:
        connection.execute("UPDATE assets SET is_active = FALSE WHERE asset_id = 'CBIL'")
    with pytest.raises(ValueError, match="inactive.*CBIL"):
        load_portfolio_specs(database_path)


def test_quality_view_detects_benchmark_total_and_reconciliation_drift(
    tmp_path: Path,
) -> None:
    database_path = _prepared_database(tmp_path)
    load_portfolio_specs(database_path)
    with duckdb.connect(str(database_path)) as connection:
        connection.execute(
            "UPDATE benchmark_weights SET weight = 0.21 "
            "WHERE benchmark_id = ? AND asset_id = 'XIC'",
            [BENCHMARK_PORTFOLIO_ID],
        )
        checks = {
            str(row[0])
            for row in connection.execute(
                "SELECT check_name FROM vw_data_quality_checks"
            ).fetchall()
        }
    assert {"BENCHMARK_WEIGHT_TOTAL", "BENCHMARK_PORTFOLIO_MISMATCH"} <= checks
