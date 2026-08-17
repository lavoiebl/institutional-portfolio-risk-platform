"""Covariance-based marginal and component volatility contribution."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np

from institutional_portfolio.portfolio_construction.optimization import CovarianceEstimate
from institutional_portfolio.risk.models import AssetRiskContribution, RiskContributionResult

WEIGHT_TOLERANCE = 0.000001
RECONCILIATION_TOLERANCE = 1e-10
SYMMETRY_TOLERANCE = 1e-10
PSD_TOLERANCE = 1e-10


def calculate_volatility_contributions(
    covariance: CovarianceEstimate,
    weights: Mapping[str, float],
) -> RiskContributionResult:
    """Decompose annualized volatility without suppressing legitimate hedge contributions."""
    asset_ids = covariance.asset_ids
    matrix = np.asarray(covariance.matrix, dtype=float)
    _validate_covariance(asset_ids, matrix)
    if set(weights) != set(asset_ids):
        raise ValueError("Weights must exactly cover covariance assets")
    vector = np.array([weights[asset_id] for asset_id in asset_ids], dtype=float)
    if not np.isfinite(vector).all() or np.any(vector < 0) or np.any(vector > 1):
        raise ValueError("Weights must be finite and within [0, 1]")
    if abs(float(vector.sum()) - 1.0) > WEIGHT_TOLERANCE:
        raise ValueError("Weights must sum to one")

    variance = float(vector @ matrix @ vector)
    if variance <= PSD_TOLERANCE:
        raise ValueError("Portfolio variance must be positive")
    volatility = float(np.sqrt(variance))
    marginal = matrix @ vector / volatility
    component = vector * marginal
    pct = component / volatility
    if abs(float(component.sum()) - volatility) > RECONCILIATION_TOLERANCE:
        raise ValueError("Component contributions do not reconcile to portfolio volatility")
    if abs(float(pct.sum()) - 1.0) > RECONCILIATION_TOLERANCE:
        raise ValueError("Percentage contributions do not reconcile to one")

    rows = tuple(
        AssetRiskContribution(
            asset_id=asset_id,
            weight=float(vector[index]),
            marginal_contribution=float(marginal[index]),
            component_contribution=float(component[index]),
            pct_contribution=float(pct[index]),
        )
        for index, asset_id in enumerate(asset_ids)
    )
    return RiskContributionResult(
        as_of_date=covariance.last_observation,
        portfolio_volatility=volatility,
        contributions=rows,
    )


def _validate_covariance(asset_ids: tuple[str, ...], matrix: np.ndarray) -> None:
    if not asset_ids or len(asset_ids) != len(set(asset_ids)):
        raise ValueError("Covariance asset identifiers must be non-empty and unique")
    expected_shape = (len(asset_ids), len(asset_ids))
    if matrix.shape != expected_shape:
        raise ValueError(f"Covariance matrix must have shape {expected_shape}")
    if not np.isfinite(matrix).all():
        raise ValueError("Covariance matrix must be finite")
    if not np.allclose(matrix, matrix.T, atol=SYMMETRY_TOLERANCE, rtol=0):
        raise ValueError("Covariance matrix must be symmetric")
    if float(np.linalg.eigvalsh(matrix).min()) < -PSD_TOLERANCE:
        raise ValueError("Covariance matrix must be positive semidefinite")
