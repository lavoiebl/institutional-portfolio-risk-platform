"""Transactional persistence for governed strategic portfolio definitions."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

import duckdb

from institutional_portfolio.data_ingestion.pipeline import ASSET_UNIVERSE
from institutional_portfolio.portfolio_construction.definitions import CORE_STATIC_PORTFOLIOS
from institutional_portfolio.portfolio_construction.models import (
    PortfolioLoadSummary,
    PortfolioSpec,
)
from institutional_portfolio.portfolio_construction.validation import validate_portfolio_set


def load_portfolio_specs(
    database_path: str | Path,
    specs: Sequence[PortfolioSpec] = CORE_STATIC_PORTFOLIOS,
) -> PortfolioLoadSummary:
    """Validate and idempotently load portfolio definitions in one transaction."""
    output_path = Path(database_path).expanduser().resolve()
    if not output_path.is_file():
        raise FileNotFoundError(
            f"Database not found: {output_path}. Build and ingest market data first."
        )

    known_ids = {asset.asset_id for asset in ASSET_UNIVERSE}
    validate_portfolio_set(specs, known_ids)
    ordered_specs = _benchmark_first(specs)

    portfolios_inserted = 0
    portfolio_weights_inserted = 0
    benchmark_weights_inserted = 0
    with duckdb.connect(str(output_path)) as connection:
        _validate_database_assets(connection, known_ids)
        connection.execute("BEGIN TRANSACTION")
        try:
            for spec in ordered_specs:
                portfolios_inserted += _load_portfolio(connection, spec)
                portfolio_weights_inserted += _load_portfolio_weights(connection, spec)

            benchmark_ids = {
                spec.benchmark_portfolio_id
                for spec in ordered_specs
                if spec.benchmark_portfolio_id is not None
            }
            by_id = {spec.portfolio_id: spec for spec in ordered_specs}
            for benchmark_id in sorted(benchmark_ids):
                benchmark_weights_inserted += _load_benchmark_weights(
                    connection, by_id[benchmark_id]
                )
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise

    return PortfolioLoadSummary(
        portfolios_inserted=portfolios_inserted,
        portfolio_weights_inserted=portfolio_weights_inserted,
        benchmark_weights_inserted=benchmark_weights_inserted,
    )


def _benchmark_first(specs: Sequence[PortfolioSpec]) -> tuple[PortfolioSpec, ...]:
    by_id = {spec.portfolio_id: spec for spec in specs}
    ordered: list[PortfolioSpec] = []
    visited: set[str] = set()

    def visit(spec: PortfolioSpec) -> None:
        if spec.portfolio_id in visited:
            return
        if spec.benchmark_portfolio_id is not None:
            visit(by_id[spec.benchmark_portfolio_id])
        visited.add(spec.portfolio_id)
        ordered.append(spec)

    for portfolio_spec in specs:
        visit(portfolio_spec)
    return tuple(ordered)


def _validate_database_assets(
    connection: duckdb.DuckDBPyConnection, required_ids: set[str]
) -> None:
    rows = connection.execute("SELECT asset_id, is_active FROM assets").fetchall()
    active_by_id = {str(asset_id): bool(is_active) for asset_id, is_active in rows}
    missing = sorted(required_ids - set(active_by_id))
    inactive = sorted(
        asset_id for asset_id in required_ids if not active_by_id.get(asset_id, False)
    )
    if missing:
        raise ValueError(f"Database is missing governed assets: {missing}")
    if inactive:
        raise ValueError(f"Governed assets are inactive: {inactive}")


def _load_portfolio(connection: duckdb.DuckDBPyConnection, spec: PortfolioSpec) -> int:
    stored = connection.execute(
        "SELECT portfolio_name, version, construction_method, benchmark_portfolio_id, "
        "base_currency, methodology_version, is_active FROM portfolios WHERE portfolio_id = ?",
        [spec.portfolio_id],
    ).fetchone()
    candidate = (
        spec.portfolio_name,
        spec.version,
        spec.construction_method,
        spec.benchmark_portfolio_id,
        spec.base_currency,
        spec.methodology_version,
        True,
    )
    if stored is not None:
        if tuple(stored) != candidate:
            raise ValueError(f"Portfolio revision conflict for {spec.portfolio_id}")
        return 0
    connection.execute(
        "INSERT INTO portfolios (portfolio_id, portfolio_name, version, construction_method, "
        "benchmark_portfolio_id, base_currency, methodology_version, is_active) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [spec.portfolio_id, *candidate],
    )
    return 1


def _load_portfolio_weights(connection: duckdb.DuckDBPyConnection, spec: PortfolioSpec) -> int:
    inserted = 0
    for allocation in spec.allocations:
        stored = connection.execute(
            "SELECT weight FROM portfolio_weights WHERE portfolio_id = ? "
            "AND effective_date = ? AND asset_id = ? AND weight_type = 'TARGET' "
            "AND methodology_version = ?",
            [
                spec.portfolio_id,
                spec.effective_date,
                allocation.asset_id,
                spec.methodology_version,
            ],
        ).fetchone()
        if stored is not None:
            if Decimal(str(stored[0])) != allocation.weight:
                raise ValueError(
                    f"Portfolio weight revision conflict for {spec.portfolio_id}/"
                    f"{allocation.asset_id}"
                )
            continue
        connection.execute(
            "INSERT INTO portfolio_weights (portfolio_id, effective_date, asset_id, weight, "
            "weight_type, methodology_version) VALUES (?, ?, ?, ?, 'TARGET', ?)",
            [
                spec.portfolio_id,
                spec.effective_date,
                allocation.asset_id,
                allocation.weight,
                spec.methodology_version,
            ],
        )
        inserted += 1
    return inserted


def _load_benchmark_weights(connection: duckdb.DuckDBPyConnection, benchmark: PortfolioSpec) -> int:
    inserted = 0
    for allocation in benchmark.allocations:
        stored = connection.execute(
            "SELECT weight FROM benchmark_weights WHERE benchmark_id = ? "
            "AND effective_date = ? AND asset_id = ? AND methodology_version = ?",
            [
                benchmark.portfolio_id,
                benchmark.effective_date,
                allocation.asset_id,
                benchmark.methodology_version,
            ],
        ).fetchone()
        if stored is not None:
            if Decimal(str(stored[0])) != allocation.weight:
                raise ValueError(
                    f"Benchmark weight revision conflict for {benchmark.portfolio_id}/"
                    f"{allocation.asset_id}"
                )
            continue
        connection.execute(
            "INSERT INTO benchmark_weights (benchmark_id, effective_date, asset_id, weight, "
            "methodology_version) VALUES (?, ?, ?, ?, ?)",
            [
                benchmark.portfolio_id,
                benchmark.effective_date,
                allocation.asset_id,
                allocation.weight,
                benchmark.methodology_version,
            ],
        )
        inserted += 1
    return inserted
