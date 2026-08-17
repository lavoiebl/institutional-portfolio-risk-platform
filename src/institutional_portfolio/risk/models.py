"""Typed results for portfolio risk analytics."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class TailRiskEstimate:
    """Historical one-period loss estimate at an explicit confidence level."""

    observations: int
    confidence_level: float
    horizon_days: int
    var_loss: float
    expected_shortfall_loss: float


@dataclass(frozen=True)
class AssetRiskContribution:
    """One asset's contribution to annualized portfolio volatility."""

    asset_id: str
    weight: float
    marginal_contribution: float
    component_contribution: float
    pct_contribution: float


@dataclass(frozen=True)
class RiskContributionResult:
    """Reconciled asset decomposition for one covariance estimate and portfolio."""

    as_of_date: date
    portfolio_volatility: float
    contributions: tuple[AssetRiskContribution, ...]


@dataclass(frozen=True)
class VaRCoverageSummary:
    """Expected-versus-observed diagnostics for one homogeneous VaR forecast series."""

    first_forecast_date: date
    last_forecast_date: date
    observations: int
    confidence_level: float
    horizon_days: int
    expected_breaches: float
    observed_breaches: int
    expected_breach_rate: float
    observed_breach_rate: float
    kupiec_lr_statistic: float
    kupiec_p_value: float
    coverage_status: str
    average_var_loss: float
    average_expected_shortfall_loss: float
    average_breach_loss: float | None
    maximum_realized_loss: float
