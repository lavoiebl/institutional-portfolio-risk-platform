"""Typed band rules and reconciled rebalance recommendations."""

from dataclasses import dataclass
from typing import Literal

Action = Literal["BUY", "SELL", "HOLD"]
Recommendation = Literal["REBALANCE_TO_TARGET", "NO_ACTION"]


@dataclass(frozen=True)
class RebalanceRule:
    """One asset's target, tolerance band, and one-way cost assumption."""

    asset_id: str
    target_weight: float
    lower_band: float
    upper_band: float
    cost_bps: float


@dataclass(frozen=True)
class RebalanceTrade:
    """One asset-level monitoring result and proposed trade."""

    asset_id: str
    current_weight: float
    target_weight: float
    lower_band: float
    upper_band: float
    breach_flag: bool
    trade_weight: float
    action: Action
    estimated_cost: float
    cost_bps: float


@dataclass(frozen=True)
class RebalanceResult:
    """A fully reconciled portfolio-level recommendation."""

    recommendation: Recommendation
    breach_count: int
    turnover: float
    estimated_cost: float
    trades: tuple[RebalanceTrade, ...]
