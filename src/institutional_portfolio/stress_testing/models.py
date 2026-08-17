"""Typed scenario definitions and reconciled stress results."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

ScenarioType = Literal["HISTORICAL", "HYPOTHETICAL"]
ImpactType = Literal[
    "OBSERVED_HISTORICAL",
    "MODELED_HISTORICAL_COMPONENT",
    "HYPOTHETICAL_ASSUMPTION",
]


@dataclass(frozen=True)
class StressAssumption:
    """One hypothetical asset-class total-return shock."""

    asset_class_id: str
    shock_return: float
    assumption_source: str


@dataclass(frozen=True)
class StressScenario:
    """Versioned historical window or hypothetical shock definition."""

    scenario_id: str
    scenario_name: str
    scenario_type: ScenarioType
    version: str
    description: str
    historical_start_date: date | None
    historical_end_date: date | None
    assumptions: tuple[StressAssumption, ...]
    methodology_version: str


@dataclass(frozen=True)
class StressAssetResult:
    """One asset's reconciled contribution to a portfolio scenario impact."""

    asset_id: str
    weight: float
    asset_impact: float
    contribution: float
    portfolio_impact: float
    impact_type: ImpactType
