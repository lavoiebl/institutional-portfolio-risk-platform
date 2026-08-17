"""Governed generation and persistence of risk contributions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb
import numpy as np

from institutional_portfolio.database import resolve_database_path
from institutional_portfolio.portfolio_construction.definitions import (
    CORE_STATIC_PORTFOLIOS,
    MINIMUM_VOLATILITY_PORTFOLIO_ID,
    RISK_PARITY_PORTFOLIO_ID,
    STRESS_RESILIENT_PORTFOLIO_ID,
)
from institutional_portfolio.portfolio_construction.optimization import (
    TRADING_DAYS_PER_YEAR,
    CovarianceConfig,
    estimate_covariance_as_of,
)
from institutional_portfolio.portfolio_construction.returns import load_return_matrix
from institutional_portfolio.risk.contribution import calculate_volatility_contributions
from institutional_portfolio.risk.models import RiskContributionResult

CONTRIBUTION_LOOKBACK = 504
CONTRIBUTION_SHRINKAGE = 0.25
CONTRIBUTION_METHODOLOGY = "risk_contribution_504d_diag25_v1"


@dataclass(frozen=True)
class RiskContributionLoadSummary:
    """Persistence and robustness diagnostics for one contribution run."""

    rows_inserted: int
    portfolios_processed: int
    as_of_date: date
    methodology_version: str
    robustness_max_covariance_difference: float


def generate_risk_contributions(
    database_path: str | Path,
    as_of_date: date,
) -> RiskContributionLoadSummary:
    """Generate a current contribution snapshot with all-observed covariance comparison."""
    path = resolve_database_path(database_path)
    asset_ids = tuple(allocation.asset_id for allocation in CORE_STATIC_PORTFOLIOS[1].allocations)
    core = load_return_matrix(path, asset_ids, as_of_date, sample_mode="CORE")
    all_observed = load_return_matrix(path, asset_ids, as_of_date, sample_mode="ALL_OBSERVED")
    config = CovarianceConfig(
        lookback_observations=CONTRIBUTION_LOOKBACK,
        diagonal_shrinkage=CONTRIBUTION_SHRINKAGE,
        annualization_factor=TRADING_DAYS_PER_YEAR,
    )
    covariance = estimate_covariance_as_of(core.frame, asset_ids, as_of_date, config)
    robustness_covariance = estimate_covariance_as_of(
        all_observed.frame, asset_ids, as_of_date, config
    )
    robustness_difference = float(np.max(np.abs(covariance.matrix - robustness_covariance.matrix)))

    inserted = 0
    with duckdb.connect(str(path)) as connection:
        connection.execute("BEGIN TRANSACTION")
        try:
            for spec in CORE_STATIC_PORTFOLIOS:
                weights = {asset_id: 0.0 for asset_id in asset_ids}
                weights.update(
                    {
                        allocation.asset_id: float(allocation.weight)
                        for allocation in spec.allocations
                    }
                )
                result = calculate_volatility_contributions(covariance, weights)
                inserted += _load_contribution_rows(
                    connection,
                    spec.portfolio_id,
                    spec.effective_date,
                    _result_type(spec.portfolio_id),
                    core.methodology_version,
                    covariance.config.lookback_observations,
                    covariance.config.diagonal_shrinkage,
                    covariance.config.annualization_factor,
                    covariance.observation_count,
                    covariance.first_observation,
                    result,
                )
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise
    return RiskContributionLoadSummary(
        rows_inserted=inserted,
        portfolios_processed=len(CORE_STATIC_PORTFOLIOS),
        as_of_date=covariance.last_observation,
        methodology_version=CONTRIBUTION_METHODOLOGY,
        robustness_max_covariance_difference=robustness_difference,
    )


def _result_type(portfolio_id: str) -> str:
    if portfolio_id in {RISK_PARITY_PORTFOLIO_ID, MINIMUM_VOLATILITY_PORTFOLIO_ID}:
        return "IN_SAMPLE_OPTIMIZED_BACKCAST"
    if portfolio_id == STRESS_RESILIENT_PORTFOLIO_ID:
        return "HYPOTHETICAL_RULE_BACKCAST"
    return "HYPOTHETICAL_STATIC_BACKCAST"


def _load_contribution_rows(
    connection: duckdb.DuckDBPyConnection,
    portfolio_id: str,
    weight_as_of_date: date,
    result_type: str,
    source_methodology: str,
    lookback: int,
    shrinkage: float,
    annualization_factor: int,
    observation_count: int,
    sample_start_date: date,
    result: RiskContributionResult,
) -> int:
    existing = {
        str(row[0]): tuple(row[1:])
        for row in connection.execute(
            "SELECT asset_id, weight, marginal_contribution, component_contribution, "
            "pct_contribution, portfolio_volatility, observation_count, sample_start_date, "
            "lookback_observations, diagonal_shrinkage, annualization_factor, "
            "reporting_currency, result_type, weight_as_of_date, sample_mode, "
            "source_methodology_version FROM risk_contributions WHERE portfolio_id = ? "
            "AND as_of_date = ? AND methodology_version = ?",
            [portfolio_id, result.as_of_date, CONTRIBUTION_METHODOLOGY],
        ).fetchall()
    }
    rows: list[tuple[object, ...]] = []
    for contribution in result.contributions:
        numeric = (
            contribution.weight,
            contribution.marginal_contribution,
            contribution.component_contribution,
            contribution.pct_contribution,
            result.portfolio_volatility,
        )
        metadata = (
            observation_count,
            sample_start_date,
            lookback,
            shrinkage,
            annualization_factor,
            "CAD",
            result_type,
            weight_as_of_date,
            "CORE",
            source_methodology,
        )
        stored = existing.get(contribution.asset_id)
        if stored is not None:
            numeric_matches = all(
                abs(float(stored[index]) - numeric[index]) <= 1e-10 for index in range(5)
            )
            stored_metadata = (
                int(stored[5]),
                stored[6],
                int(stored[7]),
                float(stored[8]),
                int(stored[9]),
                *stored[10:],
            )
            if not numeric_matches or stored_metadata != metadata:
                raise ValueError(
                    f"Risk contribution revision conflict for "
                    f"{portfolio_id}/{contribution.asset_id}"
                )
            continue
        rows.append(
            (
                portfolio_id,
                result.as_of_date,
                contribution.asset_id,
                *numeric,
                *metadata,
                CONTRIBUTION_METHODOLOGY,
            )
        )
    if rows:
        connection.executemany(
            "INSERT INTO risk_contributions (portfolio_id, as_of_date, asset_id, weight, "
            "marginal_contribution, component_contribution, pct_contribution, "
            "portfolio_volatility, observation_count, sample_start_date, "
            "lookback_observations, diagonal_shrinkage, annualization_factor, "
            "reporting_currency, result_type, weight_as_of_date, sample_mode, "
            "source_methodology_version, methodology_version) VALUES "
            "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)
