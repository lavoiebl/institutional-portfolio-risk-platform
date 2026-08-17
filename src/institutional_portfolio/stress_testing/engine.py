"""Validated asset impacts and fixed-start-weight portfolio stress calculations."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import pandas as pd

from institutional_portfolio.stress_testing.models import (
    ImpactType,
    StressAssetResult,
    StressScenario,
)

WEIGHT_TOLERANCE = 0.000001
RECONCILIATION_TOLERANCE = 1e-10


def calculate_historical_asset_impacts(
    returns: pd.DataFrame,
    scenario: StressScenario,
) -> dict[str, float]:
    """Calculate close-to-close asset total returns over a governed historical window."""
    if scenario.scenario_type != "HISTORICAL":
        raise ValueError("Historical impacts require a historical scenario")
    if scenario.historical_start_date is None or scenario.historical_end_date is None:
        raise ValueError("Historical scenario dates are required")
    _validate_returns(returns)
    start = pd.Timestamp(scenario.historical_start_date)
    end = pd.Timestamp(scenario.historical_end_date)
    if start not in returns.index or end not in returns.index:
        raise ValueError("Historical scenario boundary dates must exist in governed returns")
    window = returns.loc[(returns.index > start) & (returns.index <= end)]
    if window.empty:
        raise ValueError("Historical scenario contains no return intervals")
    impacts = np.prod(1.0 + window.to_numpy(dtype=float), axis=0) - 1.0
    return {str(asset_id): float(impacts[index]) for index, asset_id in enumerate(window.columns)}


def calculate_hypothetical_asset_impacts(
    asset_class_by_asset: Mapping[str, str],
    scenario: StressScenario,
) -> dict[str, float]:
    """Map complete asset-class assumptions to the governed assets."""
    if scenario.scenario_type != "HYPOTHETICAL":
        raise ValueError("Hypothetical impacts require a hypothetical scenario")
    if not asset_class_by_asset:
        raise ValueError("Asset-class mappings must be non-empty")
    assumptions = {item.asset_class_id: item.shock_return for item in scenario.assumptions}
    if len(assumptions) != len(scenario.assumptions):
        raise ValueError("Hypothetical scenario contains duplicate asset-class assumptions")
    required = set(asset_class_by_asset.values())
    if set(assumptions) != required:
        raise ValueError("Hypothetical assumptions must exactly cover governed asset classes")
    values = np.array(list(assumptions.values()), dtype=float)
    if not np.isfinite(values).all() or np.any(values <= -1):
        raise ValueError("Hypothetical shocks must be finite and greater than -1")
    return {
        asset_id: float(assumptions[asset_class_id])
        for asset_id, asset_class_id in asset_class_by_asset.items()
    }


def calculate_portfolio_stress(
    weights: Mapping[str, float],
    asset_impacts: Mapping[str, float],
    impact_types: Mapping[str, ImpactType],
) -> tuple[StressAssetResult, ...]:
    """Calculate fixed-start-weight contributions that reconcile to total scenario impact."""
    if set(weights) != set(asset_impacts) or set(weights) != set(impact_types):
        raise ValueError("Weights, impacts, and impact types must exactly cover the same assets")
    asset_ids = tuple(weights)
    weight_vector = np.array([weights[asset_id] for asset_id in asset_ids], dtype=float)
    impact_vector = np.array([asset_impacts[asset_id] for asset_id in asset_ids], dtype=float)
    if not np.isfinite(weight_vector).all() or np.any(weight_vector < 0):
        raise ValueError("Stress weights must be finite and non-negative")
    if abs(float(weight_vector.sum()) - 1.0) > WEIGHT_TOLERANCE:
        raise ValueError("Stress weights must sum to one")
    if not np.isfinite(impact_vector).all() or np.any(impact_vector <= -1):
        raise ValueError("Asset impacts must be finite and greater than -1")
    contributions = weight_vector * impact_vector
    portfolio_impact = float(contributions.sum())
    rows = tuple(
        StressAssetResult(
            asset_id=asset_id,
            weight=float(weight_vector[index]),
            asset_impact=float(impact_vector[index]),
            contribution=float(contributions[index]),
            portfolio_impact=portfolio_impact,
            impact_type=impact_types[asset_id],
        )
        for index, asset_id in enumerate(asset_ids)
    )
    if abs(sum(row.contribution for row in rows) - portfolio_impact) > RECONCILIATION_TOLERANCE:
        raise ValueError("Stress contributions do not reconcile to portfolio impact")
    return rows


def _validate_returns(returns: pd.DataFrame) -> None:
    if not isinstance(returns.index, pd.DatetimeIndex):
        raise ValueError("Historical returns must use a DatetimeIndex")
    if returns.empty or returns.index.has_duplicates or not returns.index.is_monotonic_increasing:
        raise ValueError("Historical return dates must be non-empty, sorted, and unique")
    if returns.columns.duplicated().any():
        raise ValueError("Historical return assets must be unique")
    values = returns.to_numpy(dtype=float)
    if not np.isfinite(values).all() or np.any(values <= -1):
        raise ValueError("Historical returns must be finite and greater than -1")
