"""Deterministic portfolio drift and threshold-rebalancing calculations."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import pandas as pd

from institutional_portfolio.rebalancing.models import (
    Action,
    RebalanceResult,
    RebalanceRule,
    RebalanceTrade,
)

TOLERANCE = 1e-10


def calculate_drifted_weights(
    returns: pd.DataFrame, targets: Mapping[str, float]
) -> dict[str, float]:
    """Let target weights drift under buy-and-hold total returns without future data."""
    if returns.empty or returns.isna().any().any():
        raise ValueError("Returns must be non-empty and complete")
    if set(returns.columns) != set(targets):
        raise ValueError("Return columns must exactly match target assets")
    vector = np.array([float(targets[str(asset)]) for asset in returns.columns])
    if not np.isfinite(vector).all() or np.any(vector < 0) or np.any(vector > 1):
        raise ValueError("Target weights must be finite and within [0, 1]")
    if abs(float(vector.sum()) - 1.0) > 0.000001:
        raise ValueError("Target weights must sum to one")
    values = returns.to_numpy(dtype=float)
    if not np.isfinite(values).all() or np.any(values <= -1):
        raise ValueError("Returns must be finite and greater than -100%")
    ending_values = vector * np.prod(1.0 + values, axis=0)
    total = float(ending_values.sum())
    if total <= 0:
        raise ValueError("Drifted portfolio value must be positive")
    return {
        str(asset): float(ending_values[index] / total)
        for index, asset in enumerate(returns.columns)
    }


def recommend_rebalance(
    current_weights: Mapping[str, float], rules: tuple[RebalanceRule, ...]
) -> RebalanceResult:
    """Apply any-breach/full-reset governance and calculate two-way turnover and costs."""
    if not rules or len({rule.asset_id for rule in rules}) != len(rules):
        raise ValueError("Rules must be non-empty with unique assets")
    if set(current_weights) != {rule.asset_id for rule in rules}:
        raise ValueError("Current weights must exactly cover rule assets")
    if abs(sum(float(value) for value in current_weights.values()) - 1.0) > 0.000001:
        raise ValueError("Current weights must sum to one")
    breaches = {
        rule.asset_id: (
            float(current_weights[rule.asset_id]) < rule.lower_band - TOLERANCE
            or float(current_weights[rule.asset_id]) > rule.upper_band + TOLERANCE
        )
        for rule in rules
    }
    reset = any(breaches.values())
    trades: list[RebalanceTrade] = []
    for rule in rules:
        current = float(current_weights[rule.asset_id])
        trade = rule.target_weight - current if reset else 0.0
        action: Action = "BUY" if trade > TOLERANCE else "SELL" if trade < -TOLERANCE else "HOLD"
        cost = abs(trade) * rule.cost_bps / 10_000.0
        trades.append(
            RebalanceTrade(
                asset_id=rule.asset_id,
                current_weight=current,
                target_weight=rule.target_weight,
                lower_band=rule.lower_band,
                upper_band=rule.upper_band,
                breach_flag=breaches[rule.asset_id],
                trade_weight=trade,
                action=action,
                estimated_cost=cost,
                cost_bps=rule.cost_bps,
            )
        )
    turnover = 0.5 * sum(abs(row.trade_weight) for row in trades)
    estimated_cost = sum(row.estimated_cost for row in trades)
    if abs(sum(row.trade_weight for row in trades)) > TOLERANCE:
        raise ValueError("Proposed trades must be self-financing")
    return RebalanceResult(
        recommendation="REBALANCE_TO_TARGET" if reset else "NO_ACTION",
        breach_count=sum(breaches.values()),
        turnover=turnover,
        estimated_cost=estimated_cost,
        trades=tuple(trades),
    )


def portfolio_volatility(
    covariance: np.ndarray, weights: Mapping[str, float], order: tuple[str, ...]
) -> float:
    """Calculate annualized volatility for weights in the covariance asset order."""
    vector = np.array([float(weights[asset_id]) for asset_id in order])
    variance = float(vector @ covariance @ vector)
    if variance < -TOLERANCE:
        raise ValueError("Portfolio variance cannot be negative")
    return float(np.sqrt(max(0.0, variance)))
