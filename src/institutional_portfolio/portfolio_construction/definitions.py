"""Canonical policy and diversified 60/40 strategic allocations."""

from datetime import date
from decimal import Decimal

from institutional_portfolio.portfolio_construction.models import (
    Allocation,
    AssetBound,
    GroupBound,
    PortfolioSpec,
)
from institutional_portfolio.portfolio_construction.stress_resilient import (
    STRESS_RESILIENT_ALLOCATIONS,
)

EFFECTIVE_DATE = date(2016, 1, 1)
METHODOLOGY_VERSION = "strategic_allocation_v1"
CONSTRAINT_VERSION = "strategic_bounds_v1"
OPTIMIZATION_CONSTRAINT_VERSION = "optimized_bounds_v1"
POLICY_PORTFOLIO_ID = "POLICY_V1"
BENCHMARK_PORTFOLIO_ID = "BENCHMARK_60_40_V1"
RISK_PARITY_PORTFOLIO_ID = "RISK_PARITY_V2"
MINIMUM_VOLATILITY_PORTFOLIO_ID = "MINIMUM_VOLATILITY_V2"
OPTIMIZATION_AS_OF_DATE = date(2026, 7, 17)
OPTIMIZATION_METHODOLOGY_VERSION = "portfolio_optimization_504d_diag25_v2"
STRESS_RESILIENT_PORTFOLIO_ID = "STRESS_RESILIENT_V1"
STRESS_RESILIENT_METHODOLOGY_VERSION = "defensive_sleeve_rule_v1"
STRESS_RESILIENT_CONSTRAINT_VERSION = "stress_resilient_bounds_v1"


def _d(value: str) -> Decimal:
    return Decimal(value)


POLICY_PORTFOLIO = PortfolioSpec(
    portfolio_id=POLICY_PORTFOLIO_ID,
    portfolio_name="Institutional Policy Portfolio",
    version="1.0",
    construction_method="POLICY_STATIC",
    benchmark_portfolio_id=BENCHMARK_PORTFOLIO_ID,
    base_currency="CAD",
    methodology_version=METHODOLOGY_VERSION,
    constraint_version=CONSTRAINT_VERSION,
    effective_date=EFFECTIVE_DATE,
    allocations=(
        Allocation("XIC", _d("0.20")),
        Allocation("VTI", _d("0.20")),
        Allocation("XEF", _d("0.15")),
        Allocation("ZAG", _d("0.20")),
        Allocation("BND", _d("0.10")),
        Allocation("CGL", _d("0.05")),
        Allocation("XRE", _d("0.05")),
        Allocation("CBIL", _d("0.05")),
    ),
    asset_bounds=(
        AssetBound("XIC", _d("0.10"), _d("0.30")),
        AssetBound("VTI", _d("0.15"), _d("0.35")),
        AssetBound("XEF", _d("0.10"), _d("0.25")),
        AssetBound("ZAG", _d("0.15"), _d("0.35")),
        AssetBound("BND", _d("0.00"), _d("0.20")),
        AssetBound("CGL", _d("0.00"), _d("0.10")),
        AssetBound("XRE", _d("0.00"), _d("0.10")),
        AssetBound("CBIL", _d("0.00"), _d("0.10")),
    ),
    group_bounds=(
        GroupBound("PUBLIC_EQUITY", ("XIC", "VTI", "XEF"), _d("0.45"), _d("0.65")),
        GroupBound("BONDS", ("ZAG", "BND"), _d("0.25"), _d("0.45")),
        GroupBound("REAL_DIVERSIFIERS", ("CGL", "XRE"), _d("0.05"), _d("0.20")),
        GroupBound("CASH", ("CBIL",), _d("0.00"), _d("0.10")),
        GroupBound("USD_TRADED", ("VTI", "BND"), _d("0.00"), _d("0.45")),
    ),
    required_asset_ids=frozenset({"XIC", "VTI", "XEF", "ZAG", "BND", "CGL", "XRE", "CBIL"}),
    eligible_asset_ids=frozenset({"XIC", "VTI", "XEF", "ZAG", "BND", "CGL", "XRE", "CBIL"}),
)

BENCHMARK_60_40 = PortfolioSpec(
    portfolio_id=BENCHMARK_PORTFOLIO_ID,
    portfolio_name="Diversified 60/40 Benchmark",
    version="1.0",
    construction_method="BENCHMARK_60_40_STATIC",
    benchmark_portfolio_id=None,
    base_currency="CAD",
    methodology_version=METHODOLOGY_VERSION,
    constraint_version=CONSTRAINT_VERSION,
    effective_date=EFFECTIVE_DATE,
    allocations=(
        Allocation("XIC", _d("0.20")),
        Allocation("VTI", _d("0.25")),
        Allocation("XEF", _d("0.15")),
        Allocation("ZAG", _d("0.30")),
        Allocation("BND", _d("0.10")),
    ),
    asset_bounds=(
        AssetBound("XIC", _d("0.10"), _d("0.30")),
        AssetBound("VTI", _d("0.15"), _d("0.35")),
        AssetBound("XEF", _d("0.10"), _d("0.25")),
        AssetBound("ZAG", _d("0.20"), _d("0.40")),
        AssetBound("BND", _d("0.00"), _d("0.20")),
    ),
    group_bounds=(
        GroupBound("PUBLIC_EQUITY", ("XIC", "VTI", "XEF"), _d("0.60"), _d("0.60")),
        GroupBound("BONDS", ("ZAG", "BND"), _d("0.40"), _d("0.40")),
    ),
    required_asset_ids=frozenset({"XIC", "VTI", "XEF", "ZAG", "BND"}),
    eligible_asset_ids=frozenset({"XIC", "VTI", "XEF", "ZAG", "BND"}),
)

OPTIMIZATION_CONSTRAINT_SPEC = PortfolioSpec(
    portfolio_id="OPTIMIZATION_GOVERNANCE_V1",
    portfolio_name="Optimization Governance Starting Portfolio",
    version="1.0",
    construction_method="OPTIMIZATION_CONSTRAINT_REFERENCE",
    benchmark_portfolio_id=None,
    base_currency="CAD",
    methodology_version="portfolio_optimization_v1",
    constraint_version=OPTIMIZATION_CONSTRAINT_VERSION,
    effective_date=EFFECTIVE_DATE,
    allocations=POLICY_PORTFOLIO.allocations,
    asset_bounds=(
        AssetBound("XIC", _d("0.05"), _d("0.30")),
        AssetBound("VTI", _d("0.05"), _d("0.35")),
        AssetBound("XEF", _d("0.05"), _d("0.25")),
        AssetBound("ZAG", _d("0.05"), _d("0.40")),
        AssetBound("BND", _d("0.00"), _d("0.30")),
        AssetBound("CGL", _d("0.00"), _d("0.15")),
        AssetBound("XRE", _d("0.00"), _d("0.15")),
        AssetBound("CBIL", _d("0.00"), _d("0.10")),
    ),
    group_bounds=(
        GroupBound("PUBLIC_EQUITY", ("XIC", "VTI", "XEF"), _d("0.25"), _d("0.65")),
        GroupBound("BONDS", ("ZAG", "BND"), _d("0.20"), _d("0.60")),
        GroupBound("REAL_DIVERSIFIERS", ("CGL", "XRE"), _d("0.05"), _d("0.25")),
        GroupBound("CASH", ("CBIL",), _d("0.00"), _d("0.10")),
        GroupBound("USD_TRADED", ("VTI", "BND"), _d("0.00"), _d("0.45")),
    ),
    required_asset_ids=POLICY_PORTFOLIO.required_asset_ids,
    eligible_asset_ids=POLICY_PORTFOLIO.eligible_asset_ids,
)

RISKY_ASSET_RISK_BUDGETS = {
    asset_id: (0.0 if asset_id == "CBIL" else 1.0 / 7.0)
    for asset_id in OPTIMIZATION_CONSTRAINT_SPEC.eligible_asset_ids
}

RISK_PARITY_PORTFOLIO = PortfolioSpec(
    portfolio_id=RISK_PARITY_PORTFOLIO_ID,
    portfolio_name="Constrained Risk-Parity Portfolio",
    version="2.0",
    construction_method="EQUAL_RISK_CONTRIBUTION_RISKY_ASSETS",
    benchmark_portfolio_id=BENCHMARK_PORTFOLIO_ID,
    base_currency="CAD",
    methodology_version=OPTIMIZATION_METHODOLOGY_VERSION,
    constraint_version=OPTIMIZATION_CONSTRAINT_VERSION,
    effective_date=OPTIMIZATION_AS_OF_DATE,
    allocations=(
        Allocation("XIC", _d("0.0940")),
        Allocation("VTI", _d("0.0757")),
        Allocation("XEF", _d("0.0853")),
        Allocation("ZAG", _d("0.3243")),
        Allocation("BND", _d("0.2360")),
        Allocation("CGL", _d("0.0755")),
        Allocation("XRE", _d("0.1090")),
        Allocation("CBIL", _d("0.0002")),
    ),
    asset_bounds=OPTIMIZATION_CONSTRAINT_SPEC.asset_bounds,
    group_bounds=OPTIMIZATION_CONSTRAINT_SPEC.group_bounds,
    required_asset_ids=OPTIMIZATION_CONSTRAINT_SPEC.required_asset_ids,
    eligible_asset_ids=OPTIMIZATION_CONSTRAINT_SPEC.eligible_asset_ids,
)

MINIMUM_VOLATILITY_PORTFOLIO = PortfolioSpec(
    portfolio_id=MINIMUM_VOLATILITY_PORTFOLIO_ID,
    portfolio_name="Constrained Minimum-Volatility Portfolio",
    version="2.0",
    construction_method="MINIMUM_VOLATILITY",
    benchmark_portfolio_id=BENCHMARK_PORTFOLIO_ID,
    base_currency="CAD",
    methodology_version=OPTIMIZATION_METHODOLOGY_VERSION,
    constraint_version=OPTIMIZATION_CONSTRAINT_VERSION,
    effective_date=OPTIMIZATION_AS_OF_DATE,
    allocations=(
        Allocation("XIC", _d("0.1480")),
        Allocation("VTI", _d("0.0500")),
        Allocation("XEF", _d("0.0520")),
        Allocation("ZAG", _d("0.4000")),
        Allocation("BND", _d("0.2000")),
        Allocation("CGL", _d("0.0092")),
        Allocation("XRE", _d("0.0408")),
        Allocation("CBIL", _d("0.1000")),
    ),
    asset_bounds=OPTIMIZATION_CONSTRAINT_SPEC.asset_bounds,
    group_bounds=OPTIMIZATION_CONSTRAINT_SPEC.group_bounds,
    required_asset_ids=OPTIMIZATION_CONSTRAINT_SPEC.required_asset_ids,
    eligible_asset_ids=OPTIMIZATION_CONSTRAINT_SPEC.eligible_asset_ids,
)

STRESS_RESILIENT_PORTFOLIO = PortfolioSpec(
    portfolio_id=STRESS_RESILIENT_PORTFOLIO_ID,
    portfolio_name="Defensive Stress-Resilient Portfolio",
    version="1.0",
    construction_method="FIXED_DEFENSIVE_SLEEVE_RULE",
    benchmark_portfolio_id=BENCHMARK_PORTFOLIO_ID,
    base_currency="CAD",
    methodology_version=STRESS_RESILIENT_METHODOLOGY_VERSION,
    constraint_version=STRESS_RESILIENT_CONSTRAINT_VERSION,
    effective_date=OPTIMIZATION_AS_OF_DATE,
    allocations=STRESS_RESILIENT_ALLOCATIONS,
    asset_bounds=OPTIMIZATION_CONSTRAINT_SPEC.asset_bounds,
    group_bounds=(
        GroupBound("PUBLIC_EQUITY", ("XIC", "VTI", "XEF"), _d("0.35"), _d("0.35")),
        GroupBound("BONDS", ("ZAG", "BND"), _d("0.35"), _d("0.35")),
        GroupBound("REAL_DIVERSIFIERS", ("CGL", "XRE"), _d("0.20"), _d("0.20")),
        GroupBound("CASH", ("CBIL",), _d("0.10"), _d("0.10")),
        GroupBound("USD_TRADED", ("VTI", "BND"), _d("0.00"), _d("0.45")),
    ),
    required_asset_ids=OPTIMIZATION_CONSTRAINT_SPEC.required_asset_ids,
    eligible_asset_ids=OPTIMIZATION_CONSTRAINT_SPEC.eligible_asset_ids,
)

CORE_STATIC_PORTFOLIOS = (
    BENCHMARK_60_40,
    POLICY_PORTFOLIO,
    RISK_PARITY_PORTFOLIO,
    MINIMUM_VOLATILITY_PORTFOLIO,
    STRESS_RESILIENT_PORTFOLIO,
)
