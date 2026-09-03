"""Reproducible empirical portfolio-optimization sensitivity runner."""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import date
from pathlib import Path

from institutional_portfolio.portfolio_construction.definitions import (
    OPTIMIZATION_CONSTRAINT_SPEC,
    POLICY_PORTFOLIO,
    RISKY_ASSET_RISK_BUDGETS,
)
from institutional_portfolio.portfolio_construction.optimization import (
    DEFAULT_SENSITIVITY_CONFIGS,
    OptimizationMethod,
    run_sensitivity_cases,
)
from institutional_portfolio.portfolio_construction.returns import (
    SampleMode,
    load_return_matrix,
)


def run_empirical_sensitivity(
    database_path: str | Path,
    as_of_date: date,
) -> list[dict[str, object]]:
    """Run the pre-registered grid and return flat auditable records."""
    asset_ids = tuple(allocation.asset_id for allocation in POLICY_PORTFOLIO.allocations)
    records: list[dict[str, object]] = []
    sample_modes: tuple[SampleMode, ...] = ("CORE", "ALL_OBSERVED")
    methods: tuple[OptimizationMethod, ...] = (
        "MINIMUM_VOLATILITY",
        "EQUAL_RISK_CONTRIBUTION",
    )
    for sample_mode in sample_modes:
        return_matrix = load_return_matrix(
            database_path, asset_ids, as_of_date, sample_mode=sample_mode
        )
        for method in methods:
            results = run_sensitivity_cases(
                return_matrix.frame,
                asset_ids,
                as_of_date,
                DEFAULT_SENSITIVITY_CONFIGS,
                OPTIMIZATION_CONSTRAINT_SPEC,
                method,
                risk_budgets=(
                    RISKY_ASSET_RISK_BUDGETS if method == "EQUAL_RISK_CONTRIBUTION" else None
                ),
            )
            for result in results:
                record: dict[str, object] = {
                    "sample_mode": sample_mode,
                    "source_return_methodology_version": return_matrix.methodology_version,
                    "method": method,
                    "lookback_observations": result.covariance.config.lookback_observations,
                    "diagonal_shrinkage": result.covariance.config.diagonal_shrinkage,
                    "first_observation": result.covariance.first_observation,
                    "last_observation": result.covariance.last_observation,
                    "common_sample_observations": return_matrix.common_observations,
                    "modeled_rows_excluded": return_matrix.modeled_rows_excluded,
                    "annualized_volatility": result.annualized_volatility,
                    "objective_value": result.objective_value,
                    "solution_selection": result.solution_selection,
                    "maximum_weight": result.maximum_weight,
                    "concentration_hhi": result.concentration_hhi,
                    "binding_constraints": ";".join(result.binding_constraints),
                }
                record.update(
                    {
                        f"weight_{asset_id}": weight
                        for asset_id, weight in zip(result.asset_ids, result.weights, strict=True)
                    }
                )
                record.update(
                    {
                        f"risk_share_{asset_id}": contribution / result.annualized_volatility
                        for asset_id, contribution in zip(
                            result.asset_ids,
                            result.volatility_contributions,
                            strict=True,
                        )
                    }
                )
                record.update(
                    {
                        f"risk_budget_{asset_id}": (
                            result.risk_budgets[index] if result.risk_budgets is not None else None
                        )
                        for index, asset_id in enumerate(result.asset_ids)
                    }
                )
                records.append(record)
    return records


def main() -> None:
    """Print the pre-registered empirical sensitivity results as CSV."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database_path", type=Path)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    records = run_empirical_sensitivity(args.database_path, args.as_of)
    writer = csv.DictWriter(sys.stdout, fieldnames=list(records[0]))
    writer.writeheader()
    writer.writerows(records)


if __name__ == "__main__":
    main()
