"""Typed strategic-allocation and governance contracts."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Allocation:
    """One explicitly stored positive target allocation."""

    asset_id: str
    weight: Decimal


@dataclass(frozen=True)
class AssetBound:
    """Permitted allocation range for one eligible asset."""

    asset_id: str
    minimum: Decimal
    maximum: Decimal


@dataclass(frozen=True)
class GroupBound:
    """Permitted aggregate range for a governed group of assets."""

    name: str
    asset_ids: tuple[str, ...]
    minimum: Decimal
    maximum: Decimal


@dataclass(frozen=True)
class PortfolioSpec:
    """Immutable, versioned portfolio definition and its governance constraints."""

    portfolio_id: str
    portfolio_name: str
    version: str
    construction_method: str
    benchmark_portfolio_id: str | None
    base_currency: str
    methodology_version: str
    constraint_version: str
    effective_date: date
    allocations: tuple[Allocation, ...]
    asset_bounds: tuple[AssetBound, ...]
    group_bounds: tuple[GroupBound, ...]
    required_asset_ids: frozenset[str]
    eligible_asset_ids: frozenset[str]


@dataclass(frozen=True)
class PortfolioLoadSummary:
    """Counts returned by an idempotent portfolio-definition load."""

    portfolios_inserted: int
    portfolio_weights_inserted: int
    benchmark_weights_inserted: int
