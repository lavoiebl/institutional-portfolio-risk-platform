"""Synthetic tests for covariance-based volatility contribution."""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from institutional_portfolio.portfolio_construction.optimization import (
    CovarianceConfig,
    CovarianceEstimate,
)
from institutional_portfolio.risk import calculate_volatility_contributions


def _estimate(matrix: list[list[float]]) -> CovarianceEstimate:
    return CovarianceEstimate(
        asset_ids=("A", "B"),
        matrix=np.array(matrix),
        observation_count=252,
        first_observation=date(2025, 1, 2),
        last_observation=date(2025, 12, 31),
        config=CovarianceConfig(252),
    )


def test_diagonal_covariance_reconciles_component_and_percentage_risk() -> None:
    result = calculate_volatility_contributions(
        _estimate([[0.04, 0.0], [0.0, 0.01]]), {"A": 0.5, "B": 0.5}
    )
    assert result.portfolio_volatility == pytest.approx(np.sqrt(0.0125))
    assert sum(row.component_contribution for row in result.contributions) == pytest.approx(
        result.portfolio_volatility
    )
    assert sum(row.pct_contribution for row in result.contributions) == pytest.approx(1.0)
    assert result.contributions[0].pct_contribution == pytest.approx(0.8)
    assert result.contributions[1].pct_contribution == pytest.approx(0.2)


def test_legitimate_negative_hedge_contribution_is_retained() -> None:
    result = calculate_volatility_contributions(
        _estimate([[0.04, -0.018], [-0.018, 0.01]]), {"A": 0.2, "B": 0.8}
    )
    assert result.contributions[0].component_contribution < 0
    assert result.contributions[0].pct_contribution < 0
    assert sum(row.pct_contribution for row in result.contributions) == pytest.approx(1.0)


def test_zero_weight_asset_is_preserved_with_zero_component() -> None:
    result = calculate_volatility_contributions(
        _estimate([[0.04, 0.01], [0.01, 0.02]]), {"A": 1.0, "B": 0.0}
    )
    assert len(result.contributions) == 2
    assert result.contributions[1].marginal_contribution != 0
    assert result.contributions[1].component_contribution == pytest.approx(0.0)


@pytest.mark.parametrize(
    ("matrix", "weights", "message"),
    [
        ([[0.04, 0.01], [0.00, 0.02]], {"A": 0.5, "B": 0.5}, "symmetric"),
        ([[0.01, 0.02], [0.02, 0.01]], {"A": 0.5, "B": 0.5}, "semidefinite"),
        ([[0.04, 0.00], [0.00, 0.01]], {"A": 0.8, "B": 0.3}, "sum to one"),
    ],
)
def test_invalid_covariance_and_weights_fail_clearly(
    matrix: list[list[float]], weights: dict[str, float], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        calculate_volatility_contributions(_estimate(matrix), weights)


def test_missing_weight_is_rejected_without_normalization() -> None:
    with pytest.raises(ValueError, match="exactly cover"):
        calculate_volatility_contributions(_estimate([[0.04, 0.0], [0.0, 0.01]]), {"A": 1.0})
