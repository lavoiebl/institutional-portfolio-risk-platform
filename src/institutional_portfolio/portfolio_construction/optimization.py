"""Constrained covariance estimation and portfolio optimization."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

import numpy as np
import pandas as pd
from scipy.optimize import minimize  # type: ignore[import-untyped]

from institutional_portfolio.portfolio_construction.models import PortfolioSpec
from institutional_portfolio.portfolio_construction.validation import validate_portfolio_spec

TRADING_DAYS_PER_YEAR = 252
OptimizationMethod = Literal["MINIMUM_VOLATILITY", "EQUAL_RISK_CONTRIBUTION"]


@dataclass(frozen=True)
class CovarianceConfig:
    """One explicit covariance-estimation sensitivity case."""

    lookback_observations: int
    diagonal_shrinkage: float = 0.0
    annualization_factor: int = TRADING_DAYS_PER_YEAR


DEFAULT_SENSITIVITY_CONFIGS = tuple(
    CovarianceConfig(lookback, shrinkage)
    for lookback in (252, 504, 756)
    for shrinkage in (0.0, 0.25, 0.5)
)


@dataclass(frozen=True)
class CovarianceEstimate:
    """An annualized covariance matrix with an auditable observation window."""

    asset_ids: tuple[str, ...]
    matrix: np.ndarray
    observation_count: int
    first_observation: date
    last_observation: date
    config: CovarianceConfig


@dataclass(frozen=True)
class OptimizationResult:
    """Validated optimized weights and portfolio-risk diagnostics."""

    method: OptimizationMethod
    asset_ids: tuple[str, ...]
    weights: tuple[float, ...]
    annualized_volatility: float
    volatility_contributions: tuple[float, ...]
    risk_budgets: tuple[float, ...] | None
    objective_value: float
    solution_selection: str
    maximum_weight: float
    concentration_hhi: float
    binding_constraints: tuple[str, ...]
    covariance: CovarianceEstimate


def estimate_covariance_as_of(
    returns: pd.DataFrame,
    asset_ids: tuple[str, ...],
    as_of_date: date,
    config: CovarianceConfig,
) -> CovarianceEstimate:
    """Estimate covariance using only observations available on or before ``as_of_date``."""
    if config.lookback_observations < 2:
        raise ValueError("lookback_observations must be at least 2")
    if not 0 <= config.diagonal_shrinkage <= 1:
        raise ValueError("diagonal_shrinkage must be between 0 and 1")
    if config.annualization_factor <= 0:
        raise ValueError("annualization_factor must be positive")
    if not asset_ids or len(asset_ids) != len(set(asset_ids)):
        raise ValueError("asset_ids must be non-empty and unique")
    if not isinstance(returns.index, pd.DatetimeIndex):
        raise ValueError("returns must use a DatetimeIndex")
    if returns.index.has_duplicates:
        raise ValueError("returns contain duplicate dates")
    if not returns.index.is_monotonic_increasing:
        raise ValueError("returns must be sorted by date")
    if len(returns.columns) != len(set(str(column) for column in returns.columns)):
        raise ValueError("returns contain duplicate asset columns")

    supplied_ids = {str(column) for column in returns.columns}
    expected_ids = set(asset_ids)
    if supplied_ids != expected_ids:
        missing = sorted(expected_ids - supplied_ids)
        unexpected = sorted(supplied_ids - expected_ids)
        raise ValueError(f"Return columns mismatch; missing={missing}, unexpected={unexpected}")

    cutoff = pd.Timestamp(as_of_date)
    if returns.index.tz is not None:
        cutoff = cutoff.tz_localize(returns.index.tz)
    window = returns.loc[returns.index <= cutoff, list(asset_ids)].tail(
        config.lookback_observations
    )
    if len(window) < config.lookback_observations:
        raise ValueError(
            f"Insufficient history: required {config.lookback_observations}, found {len(window)}"
        )
    numeric = window.apply(pd.to_numeric, errors="raise")
    values = numeric.to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Return window contains missing or non-finite values")

    sample = np.cov(values, rowvar=False, ddof=1)
    sample = np.atleast_2d(np.asarray(sample, dtype=float))
    diagonal = np.diag(np.diag(sample))
    covariance = (
        (1 - config.diagonal_shrinkage) * sample + config.diagonal_shrinkage * diagonal
    ) * config.annualization_factor
    covariance = (covariance + covariance.T) / 2
    if not np.isfinite(covariance).all() or np.any(np.diag(covariance) <= 0):
        raise ValueError("Covariance matrix must be finite with positive asset variances")
    if float(np.linalg.eigvalsh(covariance).min()) < -1e-10:
        raise ValueError("Covariance matrix is not positive semidefinite")

    return CovarianceEstimate(
        asset_ids=asset_ids,
        matrix=covariance,
        observation_count=len(numeric),
        first_observation=numeric.index[0].date(),
        last_observation=numeric.index[-1].date(),
        config=config,
    )


def optimize_portfolio(
    covariance: CovarianceEstimate,
    constraint_spec: PortfolioSpec,
    method: OptimizationMethod,
    risk_budgets: dict[str, float] | None = None,
    tolerance: float = 1e-9,
    maximum_iterations: int = 2_000,
) -> OptimizationResult:
    """Optimize within governed asset/group bounds and reject non-converged results."""
    if tolerance <= 0 or maximum_iterations <= 0:
        raise ValueError("Optimizer tolerance and iteration limit must be positive")
    asset_ids = covariance.asset_ids
    _validate_covariance_estimate(covariance)
    if set(asset_ids) != set(constraint_spec.eligible_asset_ids):
        raise ValueError("Covariance assets must exactly match eligible constraint assets")
    validate_portfolio_spec(constraint_spec, asset_ids)
    if method not in ("MINIMUM_VOLATILITY", "EQUAL_RISK_CONTRIBUTION"):
        raise ValueError(f"Unsupported optimization method: {method}")
    budget_vector = _risk_budget_vector(asset_ids, method, risk_budgets)

    bounds_by_id = {bound.asset_id: bound for bound in constraint_spec.asset_bounds}
    bounds = [
        (float(bounds_by_id[asset_id].minimum), float(bounds_by_id[asset_id].maximum))
        for asset_id in asset_ids
    ]
    constraints = _scipy_constraints(asset_ids, constraint_spec)
    start_by_id = {
        allocation.asset_id: float(allocation.weight) for allocation in constraint_spec.allocations
    }
    initial = np.array([start_by_id.get(asset_id, 0.0) for asset_id in asset_ids])
    _validate_candidate(initial, asset_ids, constraint_spec, tolerance=1e-7)

    if method == "MINIMUM_VOLATILITY":

        def objective(weights: np.ndarray) -> float:
            return float(weights @ covariance.matrix @ weights)

    else:

        def objective(weights: np.ndarray) -> float:
            variance = float(weights @ covariance.matrix @ weights)
            if variance <= 0:
                return float("inf")
            variance_contributions = weights * (covariance.matrix @ weights)
            targets = variance * budget_vector
            return float(np.sum(np.square(variance_contributions - targets)) / variance**2)

    starting_points = [initial]
    if method == "EQUAL_RISK_CONTRIBUTION":
        minimum_variance = minimize(
            lambda weights: float(weights @ covariance.matrix @ weights),
            initial,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"ftol": tolerance, "maxiter": maximum_iterations, "disp": False},
        )
        if bool(minimum_variance.success):
            minimum_variance_weights = np.asarray(minimum_variance.x, dtype=float)
            starting_points.extend(
                (1 - blend) * initial + blend * minimum_variance_weights
                for blend in (0.25, 0.5, 0.75, 1.0)
            )

    attempts = [
        minimize(
            objective,
            starting_point,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"ftol": tolerance, "maxiter": maximum_iterations, "disp": False},
        )
        for starting_point in starting_points
    ]
    successful = [result for result in attempts if bool(result.success)]
    if not successful:
        messages = "; ".join(str(result.message) for result in attempts)
        raise ValueError(f"Optimizer failed to converge from all starts: {messages}")
    if method == "EQUAL_RISK_CONTRIBUTION" and np.any(budget_vector == 0):
        best_objective = min(float(result.fun) for result in successful)
        equivalent = [
            result for result in successful if float(result.fun) <= best_objective + tolerance
        ]
        zero_budget_indices = np.flatnonzero(budget_vector == 0)
        raw_result = min(
            equivalent,
            key=lambda result: (
                float(np.asarray(result.x, dtype=float)[zero_budget_indices].sum()),
                float(result.fun),
                tuple(float(value) for value in np.asarray(result.x, dtype=float)),
            ),
        )
        solution_selection = "MIN_ZERO_BUDGET_WEIGHT_WITHIN_SOLVER_TOLERANCE"
    else:
        raw_result = min(successful, key=lambda result: float(result.fun))
        solution_selection = "LOWEST_OBJECTIVE"
    weights = np.asarray(raw_result.x, dtype=float)
    _validate_candidate(weights, asset_ids, constraint_spec, tolerance=1e-6)

    variance = float(weights @ covariance.matrix @ weights)
    if variance <= 0:
        raise ValueError("Optimized portfolio variance must be positive")
    volatility = float(np.sqrt(variance))
    contributions = weights * (covariance.matrix @ weights) / volatility
    if abs(float(contributions.sum()) - volatility) > 1e-8:
        raise ValueError("Volatility contributions do not reconcile to portfolio volatility")

    return OptimizationResult(
        method=method,
        asset_ids=asset_ids,
        weights=tuple(float(value) for value in weights),
        annualized_volatility=volatility,
        volatility_contributions=tuple(float(value) for value in contributions),
        risk_budgets=(
            tuple(float(value) for value in budget_vector)
            if method == "EQUAL_RISK_CONTRIBUTION"
            else None
        ),
        objective_value=float(raw_result.fun),
        solution_selection=solution_selection,
        maximum_weight=float(weights.max()),
        concentration_hhi=float(weights @ weights),
        binding_constraints=_binding_constraints(
            weights, asset_ids, constraint_spec, tolerance=1e-5
        ),
        covariance=covariance,
    )


def run_sensitivity_cases(
    returns: pd.DataFrame,
    asset_ids: tuple[str, ...],
    as_of_date: date,
    configs: tuple[CovarianceConfig, ...],
    constraint_spec: PortfolioSpec,
    method: OptimizationMethod,
    risk_budgets: dict[str, float] | None = None,
) -> tuple[OptimizationResult, ...]:
    """Run explicit estimator/lookback cases without selecting a preferred result."""
    if not configs:
        raise ValueError("At least one covariance sensitivity case is required")
    return tuple(
        optimize_portfolio(
            estimate_covariance_as_of(returns, asset_ids, as_of_date, config),
            constraint_spec,
            method,
            risk_budgets=risk_budgets,
        )
        for config in configs
    )


def _risk_budget_vector(
    asset_ids: tuple[str, ...],
    method: OptimizationMethod,
    risk_budgets: dict[str, float] | None,
) -> np.ndarray:
    if method == "MINIMUM_VOLATILITY":
        if risk_budgets is not None:
            raise ValueError("Risk budgets apply only to equal-risk-contribution optimization")
        return np.zeros(len(asset_ids), dtype=float)
    if risk_budgets is None:
        return np.full(len(asset_ids), 1.0 / len(asset_ids), dtype=float)
    if set(risk_budgets) != set(asset_ids):
        raise ValueError("Risk budgets must exactly cover covariance assets")
    vector = np.array([risk_budgets[asset_id] for asset_id in asset_ids], dtype=float)
    if not np.isfinite(vector).all() or np.any(vector < 0):
        raise ValueError("Risk budgets must be finite and non-negative")
    if abs(float(vector.sum()) - 1) > 1e-9:
        raise ValueError("Risk budgets must sum to one")
    return vector


def _scipy_constraints(asset_ids: tuple[str, ...], spec: PortfolioSpec) -> list[dict[str, object]]:
    constraints: list[dict[str, object]] = [
        {"type": "eq", "fun": lambda weights: float(np.sum(weights) - 1)}
    ]
    index_by_id = {asset_id: index for index, asset_id in enumerate(asset_ids)}
    for group in spec.group_bounds:
        indices = tuple(index_by_id[asset_id] for asset_id in group.asset_ids)
        minimum = float(group.minimum)
        maximum = float(group.maximum)
        constraints.append(
            {
                "type": "ineq",
                "fun": lambda weights, idx=indices, floor=minimum: float(
                    np.sum(weights[list(idx)]) - floor
                ),
            }
        )
        constraints.append(
            {
                "type": "ineq",
                "fun": lambda weights, idx=indices, ceiling=maximum: float(
                    ceiling - np.sum(weights[list(idx)])
                ),
            }
        )
    return constraints


def _validate_covariance_estimate(estimate: CovarianceEstimate) -> None:
    asset_count = len(estimate.asset_ids)
    if not estimate.asset_ids or asset_count != len(set(estimate.asset_ids)):
        raise ValueError("Covariance asset identifiers must be non-empty and unique")
    if estimate.matrix.shape != (asset_count, asset_count):
        raise ValueError("Covariance dimensions must match asset identifiers")
    if not np.isfinite(estimate.matrix).all():
        raise ValueError("Covariance matrix must contain only finite values")
    if not np.allclose(estimate.matrix, estimate.matrix.T, atol=1e-12, rtol=0):
        raise ValueError("Covariance matrix must be symmetric")
    if np.any(np.diag(estimate.matrix) <= 0):
        raise ValueError("Covariance matrix must have positive asset variances")
    if float(np.linalg.eigvalsh(estimate.matrix).min()) < -1e-10:
        raise ValueError("Covariance matrix must be positive semidefinite")


def _validate_candidate(
    weights: np.ndarray,
    asset_ids: tuple[str, ...],
    spec: PortfolioSpec,
    tolerance: float,
) -> None:
    if not np.isfinite(weights).all():
        raise ValueError("Portfolio weights must be finite")
    if abs(float(weights.sum()) - 1) > tolerance:
        raise ValueError("Portfolio weights do not satisfy full investment")
    bounds_by_id = {bound.asset_id: bound for bound in spec.asset_bounds}
    weights_by_id = dict(zip(asset_ids, weights, strict=True))
    for asset_id, weight in weights_by_id.items():
        bound = bounds_by_id[asset_id]
        if weight < float(bound.minimum) - tolerance or weight > float(bound.maximum) + tolerance:
            raise ValueError(f"Weight for {asset_id} violates governed bounds")
    for group in spec.group_bounds:
        group_weight = sum(weights_by_id[asset_id] for asset_id in group.asset_ids)
        if (
            group_weight < float(group.minimum) - tolerance
            or group_weight > float(group.maximum) + tolerance
        ):
            raise ValueError(f"Weight for group {group.name} violates governed bounds")


def _binding_constraints(
    weights: np.ndarray,
    asset_ids: tuple[str, ...],
    spec: PortfolioSpec,
    tolerance: float,
) -> tuple[str, ...]:
    labels: list[str] = []
    bounds_by_id = {bound.asset_id: bound for bound in spec.asset_bounds}
    weights_by_id = dict(zip(asset_ids, weights, strict=True))
    for asset_id, weight in weights_by_id.items():
        bound = bounds_by_id[asset_id]
        if abs(weight - float(bound.minimum)) <= tolerance:
            labels.append(f"ASSET_MIN:{asset_id}")
        if abs(weight - float(bound.maximum)) <= tolerance:
            labels.append(f"ASSET_MAX:{asset_id}")
    for group in spec.group_bounds:
        group_weight = sum(weights_by_id[asset_id] for asset_id in group.asset_ids)
        if abs(group_weight - float(group.minimum)) <= tolerance:
            labels.append(f"GROUP_MIN:{group.name}")
        if abs(group_weight - float(group.maximum)) <= tolerance:
            labels.append(f"GROUP_MAX:{group.name}")
    return tuple(labels)
