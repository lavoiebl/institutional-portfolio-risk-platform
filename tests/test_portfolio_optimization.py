"""Synthetic validation for covariance estimation and constrained optimizers."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from institutional_portfolio.portfolio_construction.definitions import (
    OPTIMIZATION_CONSTRAINT_SPEC,
    POLICY_PORTFOLIO,
    RISKY_ASSET_RISK_BUDGETS,
)
from institutional_portfolio.portfolio_construction.models import Allocation, AssetBound
from institutional_portfolio.portfolio_construction.optimization import (
    DEFAULT_SENSITIVITY_CONFIGS,
    CovarianceConfig,
    CovarianceEstimate,
    estimate_covariance_as_of,
    optimize_portfolio,
    run_sensitivity_cases,
)

ASSETS = tuple(allocation.asset_id for allocation in POLICY_PORTFOLIO.allocations)


def _synthetic_returns(rows: int = 80) -> pd.DataFrame:
    index = pd.bdate_range("2020-01-01", periods=rows)
    time = np.arange(rows, dtype=float)
    data = {
        asset_id: 0.0002
        + (0.002 + column * 0.0004) * np.sin(time * (0.11 + column * 0.013))
        + 0.0003 * np.cos(time * (0.07 + column * 0.009))
        for column, asset_id in enumerate(ASSETS)
    }
    return pd.DataFrame(data, index=index)


def _identity_estimate(asset_ids: tuple[str, ...]) -> CovarianceEstimate:
    return CovarianceEstimate(
        asset_ids=asset_ids,
        matrix=np.eye(len(asset_ids), dtype=float),
        observation_count=60,
        first_observation=date(2020, 1, 1),
        last_observation=date(2020, 3, 31),
        config=CovarianceConfig(60),
    )


def test_covariance_window_excludes_future_observations() -> None:
    returns = _synthetic_returns(50)
    as_of = returns.index[39].date()
    config = CovarianceConfig(lookback_observations=30, diagonal_shrinkage=0.2)
    baseline = estimate_covariance_as_of(returns, ASSETS, as_of, config)
    changed = returns.copy()
    changed.iloc[40:, :] = 100.0
    revised = estimate_covariance_as_of(changed, ASSETS, as_of, config)
    np.testing.assert_allclose(baseline.matrix, revised.matrix)
    assert baseline.last_observation == as_of
    assert baseline.observation_count == 30


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda frame: frame.drop(columns=["CBIL"]), "columns mismatch"),
        (lambda frame: frame.iloc[::-1], "sorted by date"),
        (lambda frame: pd.concat([frame, frame.iloc[[-1]]]), "duplicate dates"),
        (lambda frame: frame.assign(CBIL=np.nan), "missing or non-finite"),
    ],
)
def test_covariance_input_defects_fail_clearly(mutation: object, message: str) -> None:
    returns = mutation(_synthetic_returns())  # type: ignore[operator]
    with pytest.raises(ValueError, match=message):
        estimate_covariance_as_of(returns, ASSETS, date(2021, 1, 1), CovarianceConfig(30))


def test_minimum_volatility_respects_policy_constraints_and_improves_variance() -> None:
    diagonal = np.diag([0.20, 0.30, 0.25, 0.08, 0.10, 0.15, 0.22, 0.02]) ** 2
    estimate = replace(_identity_estimate(ASSETS), matrix=diagonal)
    result = optimize_portfolio(estimate, POLICY_PORTFOLIO, "MINIMUM_VOLATILITY")
    weights = dict(zip(result.asset_ids, result.weights, strict=True))
    policy_weights = np.array(
        [float(allocation.weight) for allocation in POLICY_PORTFOLIO.allocations]
    )
    policy_volatility = float(np.sqrt(policy_weights @ diagonal @ policy_weights))

    assert sum(result.weights) == pytest.approx(1.0)
    assert result.annualized_volatility <= policy_volatility
    assert sum(weights[asset] for asset in ("XIC", "VTI", "XEF")) >= 0.45 - 1e-6
    assert sum(weights[asset] for asset in ("ZAG", "BND")) >= 0.25 - 1e-6
    assert result.maximum_weight <= 0.35 + 1e-6
    assert "GROUP_MIN:PUBLIC_EQUITY" in result.binding_constraints
    assert sum(result.volatility_contributions) == pytest.approx(result.annualized_volatility)


def test_equal_risk_contribution_matches_risk_budgets_when_unconstrained() -> None:
    allocations = tuple(Allocation(asset_id, Decimal("0.125")) for asset_id in ASSETS)
    unconstrained = replace(
        POLICY_PORTFOLIO,
        allocations=allocations,
        asset_bounds=tuple(AssetBound(asset_id, Decimal("0"), Decimal("1")) for asset_id in ASSETS),
        group_bounds=(),
    )
    result = optimize_portfolio(
        _identity_estimate(ASSETS), unconstrained, "EQUAL_RISK_CONTRIBUTION"
    )
    assert result.weights == pytest.approx([0.125] * len(ASSETS), abs=1e-7)
    assert result.volatility_contributions == pytest.approx(
        [result.annualized_volatility / len(ASSETS)] * len(ASSETS), abs=1e-7
    )


def test_zero_cash_risk_budget_is_applied_to_risky_assets() -> None:
    allocations = tuple(Allocation(asset_id, Decimal("0.125")) for asset_id in ASSETS)
    unconstrained = replace(
        POLICY_PORTFOLIO,
        allocations=allocations,
        asset_bounds=tuple(AssetBound(asset_id, Decimal("0"), Decimal("1")) for asset_id in ASSETS),
        group_bounds=(),
    )
    result = optimize_portfolio(
        _identity_estimate(ASSETS),
        unconstrained,
        "EQUAL_RISK_CONTRIBUTION",
        risk_budgets=RISKY_ASSET_RISK_BUDGETS,
    )
    weights = dict(zip(result.asset_ids, result.weights, strict=True))
    risk_shares = {
        asset_id: contribution / result.annualized_volatility
        for asset_id, contribution in zip(
            result.asset_ids, result.volatility_contributions, strict=True
        )
    }
    assert weights["CBIL"] == pytest.approx(0.0, abs=1e-6)
    assert [risk_shares[asset_id] for asset_id in ASSETS if asset_id != "CBIL"] == pytest.approx(
        [1 / 7] * 7, abs=1e-6
    )
    assert risk_shares["CBIL"] == pytest.approx(0.0, abs=1e-7)
    assert result.solution_selection == "MIN_ZERO_BUDGET_WEIGHT_WITHIN_SOLVER_TOLERANCE"


def test_optimizer_specific_constraints_are_valid_and_broader() -> None:
    result = optimize_portfolio(
        _identity_estimate(ASSETS),
        OPTIMIZATION_CONSTRAINT_SPEC,
        "EQUAL_RISK_CONTRIBUTION",
        risk_budgets=RISKY_ASSET_RISK_BUDGETS,
    )
    assert sum(result.weights) == pytest.approx(1.0)
    assert result.solution_selection == "MIN_ZERO_BUDGET_WEIGHT_WITHIN_SOLVER_TOLERANCE"
    assert result.maximum_weight <= 0.40 + 1e-6
    policy_vti_minimum = next(
        bound.minimum for bound in POLICY_PORTFOLIO.asset_bounds if bound.asset_id == "VTI"
    )
    optimized_vti_minimum = next(
        bound.minimum
        for bound in OPTIMIZATION_CONSTRAINT_SPEC.asset_bounds
        if bound.asset_id == "VTI"
    )
    assert optimized_vti_minimum < policy_vti_minimum


def test_invalid_risk_budgets_are_rejected() -> None:
    with pytest.raises(ValueError, match="exactly cover"):
        optimize_portfolio(
            _identity_estimate(ASSETS),
            POLICY_PORTFOLIO,
            "EQUAL_RISK_CONTRIBUTION",
            risk_budgets={"XIC": 1.0},
        )


def test_sensitivity_cases_are_explicit_and_deterministic() -> None:
    returns = _synthetic_returns(80)
    configs = (CovarianceConfig(40, 0.0), CovarianceConfig(60, 0.25))
    first = run_sensitivity_cases(
        returns,
        ASSETS,
        returns.index[-1].date(),
        configs,
        POLICY_PORTFOLIO,
        "MINIMUM_VOLATILITY",
    )
    second = run_sensitivity_cases(
        returns,
        ASSETS,
        returns.index[-1].date(),
        configs,
        POLICY_PORTFOLIO,
        "MINIMUM_VOLATILITY",
    )
    assert [result.weights for result in first] == pytest.approx(
        [result.weights for result in second]
    )
    assert [result.covariance.observation_count for result in first] == [40, 60]
    assert first[0].weights != pytest.approx(first[1].weights, abs=1e-5)


def test_default_sensitivity_grid_is_preregistered() -> None:
    assert {
        (config.lookback_observations, config.diagonal_shrinkage)
        for config in DEFAULT_SENSITIVITY_CONFIGS
    } == {(lookback, shrinkage) for lookback in (252, 504, 756) for shrinkage in (0.0, 0.25, 0.5)}


@pytest.mark.parametrize(
    ("matrix", "message"),
    [
        (np.eye(7), "dimensions"),
        (np.full((8, 8), np.nan), "finite"),
        (np.eye(8) + np.triu(np.ones((8, 8)), 1), "symmetric"),
        (np.diag([1.0] * 7 + [0.0]), "positive asset variances"),
    ],
)
def test_optimizer_rejects_invalid_covariance_matrices(matrix: np.ndarray, message: str) -> None:
    estimate = replace(_identity_estimate(ASSETS), matrix=matrix)
    with pytest.raises(ValueError, match=message):
        optimize_portfolio(estimate, POLICY_PORTFOLIO, "MINIMUM_VOLATILITY")
