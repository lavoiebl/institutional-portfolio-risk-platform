"""Governed generation and persistence of stress tests."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb

from institutional_portfolio.data_ingestion.pipeline import METHODOLOGY_VERSION
from institutional_portfolio.database import resolve_database_path
from institutional_portfolio.portfolio_construction.definitions import (
    CORE_STATIC_PORTFOLIOS,
    MINIMUM_VOLATILITY_PORTFOLIO_ID,
    RISK_PARITY_PORTFOLIO_ID,
    STRESS_RESILIENT_PORTFOLIO_ID,
)
from institutional_portfolio.portfolio_construction.returns import load_return_matrix
from institutional_portfolio.stress_testing.definitions import ALL_STRESS_SCENARIOS
from institutional_portfolio.stress_testing.engine import (
    calculate_historical_asset_impacts,
    calculate_hypothetical_asset_impacts,
    calculate_portfolio_stress,
)
from institutional_portfolio.stress_testing.models import (
    ImpactType,
    StressAssetResult,
    StressScenario,
)

CALCULATION_METHOD = "FIXED_START_WEIGHT_HOLDING_PERIOD"


@dataclass(frozen=True)
class StressLoadSummary:
    """Inserted row counts for one governed stress-testing run."""

    scenario_rows_inserted: int
    assumption_rows_inserted: int
    result_rows_inserted: int
    scenarios_processed: int
    portfolios_processed: int
    methodology_version: str


def generate_stress_tests(
    database_path: str | Path,
    as_of_date: date,
) -> StressLoadSummary:
    """Generate seven governed scenarios for all five static target portfolios."""
    path = resolve_database_path(database_path)
    asset_ids = tuple(allocation.asset_id for allocation in CORE_STATIC_PORTFOLIOS[1].allocations)
    return_matrix = load_return_matrix(path, asset_ids, as_of_date, sample_mode="CORE")
    asset_classes = _load_asset_classes(path, asset_ids)
    modeled_by_scenario = {
        scenario.scenario_id: _modeled_assets(path, scenario, asset_ids)
        for scenario in ALL_STRESS_SCENARIOS
        if scenario.scenario_type == "HISTORICAL"
    }
    scenario_inserted = 0
    assumption_inserted = 0
    result_inserted = 0
    with duckdb.connect(str(path)) as connection:
        connection.execute("BEGIN TRANSACTION")
        try:
            for scenario in ALL_STRESS_SCENARIOS:
                scenario_inserted += _load_scenario(connection, scenario)
                assumption_inserted += _load_assumptions(connection, scenario)
                if scenario.scenario_type == "HISTORICAL":
                    impacts = calculate_historical_asset_impacts(return_matrix.frame, scenario)
                    modeled_assets = modeled_by_scenario[scenario.scenario_id]
                    impact_types: dict[str, ImpactType] = {
                        asset_id: (
                            "MODELED_HISTORICAL_COMPONENT"
                            if asset_id in modeled_assets
                            else "OBSERVED_HISTORICAL"
                        )
                        for asset_id in asset_ids
                    }
                    source_methodology = METHODOLOGY_VERSION
                else:
                    impacts = calculate_hypothetical_asset_impacts(asset_classes, scenario)
                    impact_types = {asset_id: "HYPOTHETICAL_ASSUMPTION" for asset_id in asset_ids}
                    source_methodology = scenario.methodology_version
                for spec in CORE_STATIC_PORTFOLIOS:
                    weights = {asset_id: 0.0 for asset_id in asset_ids}
                    weights.update(
                        {
                            allocation.asset_id: float(allocation.weight)
                            for allocation in spec.allocations
                        }
                    )
                    rows = calculate_portfolio_stress(weights, impacts, impact_types)
                    result_inserted += _load_results(
                        connection,
                        scenario,
                        spec.portfolio_id,
                        spec.effective_date,
                        _result_type(spec.portfolio_id),
                        source_methodology,
                        rows,
                    )
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise
    return StressLoadSummary(
        scenario_rows_inserted=scenario_inserted,
        assumption_rows_inserted=assumption_inserted,
        result_rows_inserted=result_inserted,
        scenarios_processed=len(ALL_STRESS_SCENARIOS),
        portfolios_processed=len(CORE_STATIC_PORTFOLIOS),
        methodology_version=ALL_STRESS_SCENARIOS[0].methodology_version,
    )


def _load_asset_classes(path: Path, asset_ids: tuple[str, ...]) -> dict[str, str]:
    placeholders = ", ".join("?" for _ in asset_ids)
    with duckdb.connect(str(path), read_only=True) as connection:
        rows = connection.execute(
            f"SELECT asset_id, asset_class_id FROM assets WHERE asset_id IN ({placeholders})",
            list(asset_ids),
        ).fetchall()
    mapping = {str(asset_id): str(asset_class_id) for asset_id, asset_class_id in rows}
    if set(mapping) != set(asset_ids):
        raise ValueError("Governed asset-class mappings are incomplete")
    return mapping


def _modeled_assets(
    path: Path,
    scenario: StressScenario,
    asset_ids: tuple[str, ...],
) -> set[str]:
    if scenario.historical_start_date is None or scenario.historical_end_date is None:
        raise ValueError("Historical dates are required for modeled-impact lineage")
    placeholders = ", ".join("?" for _ in asset_ids)
    with duckdb.connect(str(path), read_only=True) as connection:
        rows = connection.execute(
            "SELECT asset_id FROM daily_returns "
            f"WHERE asset_id IN ({placeholders}) AND return_date > ? AND return_date <= ? "
            "AND methodology_version = ? GROUP BY asset_id "
            "HAVING BOOL_OR(is_model_estimate)",
            [
                *asset_ids,
                scenario.historical_start_date,
                scenario.historical_end_date,
                METHODOLOGY_VERSION,
            ],
        ).fetchall()
    return {str(row[0]) for row in rows}


def _result_type(portfolio_id: str) -> str:
    if portfolio_id in {RISK_PARITY_PORTFOLIO_ID, MINIMUM_VOLATILITY_PORTFOLIO_ID}:
        return "IN_SAMPLE_OPTIMIZED_BACKCAST"
    if portfolio_id == STRESS_RESILIENT_PORTFOLIO_ID:
        return "HYPOTHETICAL_RULE_BACKCAST"
    return "HYPOTHETICAL_STATIC_BACKCAST"


def _load_scenario(connection: duckdb.DuckDBPyConnection, scenario: StressScenario) -> int:
    existing = connection.execute(
        "SELECT scenario_name, scenario_type, version, description, historical_start_date, "
        "historical_end_date, reporting_currency, calculation_method, methodology_version "
        "FROM stress_scenarios WHERE scenario_id = ?",
        [scenario.scenario_id],
    ).fetchone()
    candidate = (
        scenario.scenario_name,
        scenario.scenario_type,
        scenario.version,
        scenario.description,
        scenario.historical_start_date,
        scenario.historical_end_date,
        "CAD",
        CALCULATION_METHOD,
        scenario.methodology_version,
    )
    if existing is not None:
        if tuple(existing) != candidate:
            raise ValueError(f"Stress scenario revision conflict for {scenario.scenario_id}")
        return 0
    connection.execute(
        "INSERT INTO stress_scenarios (scenario_id, scenario_name, scenario_type, version, "
        "description, historical_start_date, historical_end_date, reporting_currency, "
        "calculation_method, methodology_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [scenario.scenario_id, *candidate],
    )
    return 1


def _load_assumptions(
    connection: duckdb.DuckDBPyConnection,
    scenario: StressScenario,
) -> int:
    existing = {
        str(row[0]): (float(row[1]), str(row[2]))
        for row in connection.execute(
            "SELECT asset_class_id, shock_return, assumption_source FROM stress_assumptions "
            "WHERE scenario_id = ? AND methodology_version = ?",
            [scenario.scenario_id, scenario.methodology_version],
        ).fetchall()
    }
    inserted = 0
    for assumption in scenario.assumptions:
        candidate = (assumption.shock_return, assumption.assumption_source)
        stored = existing.get(assumption.asset_class_id)
        if stored is not None:
            if abs(stored[0] - candidate[0]) > 1e-10 or stored[1] != candidate[1]:
                raise ValueError(
                    f"Stress assumption revision conflict for "
                    f"{scenario.scenario_id}/{assumption.asset_class_id}"
                )
            continue
        connection.execute(
            "INSERT INTO stress_assumptions (scenario_id, asset_class_id, shock_return, "
            "assumption_source, methodology_version) VALUES (?, ?, ?, ?, ?)",
            [
                scenario.scenario_id,
                assumption.asset_class_id,
                assumption.shock_return,
                assumption.assumption_source,
                scenario.methodology_version,
            ],
        )
        inserted += 1
    return inserted


def _load_results(
    connection: duckdb.DuckDBPyConnection,
    scenario: StressScenario,
    portfolio_id: str,
    weight_as_of_date: date,
    result_type: str,
    source_methodology: str,
    rows: tuple[StressAssetResult, ...],
) -> int:
    existing = {
        str(row[0]): tuple(row[1:])
        for row in connection.execute(
            "SELECT asset_id, weight, asset_impact, contribution, portfolio_impact, "
            "impact_type, reporting_currency, result_type, weight_as_of_date, sample_mode, "
            "source_methodology_version, calculation_method FROM stress_results "
            "WHERE scenario_id = ? AND portfolio_id = ? AND methodology_version = ?",
            [scenario.scenario_id, portfolio_id, scenario.methodology_version],
        ).fetchall()
    }
    inserted = 0
    for raw_row in rows:
        numeric = (
            raw_row.weight,
            raw_row.asset_impact,
            raw_row.contribution,
            raw_row.portfolio_impact,
        )
        metadata = (
            raw_row.impact_type,
            "CAD",
            result_type,
            weight_as_of_date,
            "CORE",
            source_methodology,
            CALCULATION_METHOD,
        )
        stored = existing.get(raw_row.asset_id)
        if stored is not None:
            numeric_matches = all(
                abs(float(stored[index]) - numeric[index]) <= 1e-10 for index in range(4)
            )
            if not numeric_matches or tuple(stored[4:]) != metadata:
                raise ValueError(
                    f"Stress result revision conflict for "
                    f"{scenario.scenario_id}/{portfolio_id}/{raw_row.asset_id}"
                )
            continue
        connection.execute(
            "INSERT INTO stress_results (scenario_id, portfolio_id, asset_id, weight, "
            "asset_impact, contribution, portfolio_impact, impact_type, reporting_currency, "
            "result_type, weight_as_of_date, sample_mode, source_methodology_version, "
            "calculation_method, methodology_version) VALUES "
            "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                scenario.scenario_id,
                portfolio_id,
                raw_row.asset_id,
                *numeric,
                *metadata,
                scenario.methodology_version,
            ],
        )
        inserted += 1
    return inserted
