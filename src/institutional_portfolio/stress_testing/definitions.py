"""Pre-specified historical windows and illustrative hypothetical shocks."""

from datetime import date

from institutional_portfolio.stress_testing.models import StressAssumption, StressScenario

STRESS_METHODOLOGY_VERSION = "stress_fixed_start_weight_v1"
ASSUMPTION_SOURCE = "ILLUSTRATIVE_GOVERNANCE_ASSUMPTION_V1"
ASSET_CLASS_IDS = (
    "CA_EQ",
    "US_EQ",
    "INTL_EQ",
    "CA_BOND",
    "GLOBAL_BOND",
    "GOLD",
    "REAL_ESTATE",
    "CASH",
)


def _hypothetical(
    scenario_id: str,
    name: str,
    description: str,
    shocks: tuple[float, ...],
) -> StressScenario:
    return StressScenario(
        scenario_id=scenario_id,
        scenario_name=name,
        scenario_type="HYPOTHETICAL",
        version="1.0",
        description=description,
        historical_start_date=None,
        historical_end_date=None,
        assumptions=tuple(
            StressAssumption(asset_class_id, shock, ASSUMPTION_SOURCE)
            for asset_class_id, shock in zip(ASSET_CLASS_IDS, shocks, strict=True)
        ),
        methodology_version=STRESS_METHODOLOGY_VERSION,
    )


HISTORICAL_SCENARIOS = (
    StressScenario(
        "COVID_SELL_OFF_2020",
        "COVID-19 sell-off",
        "HISTORICAL",
        "1.0",
        "Close-to-close proxy returns from the 2020-02-19 equity peak through 2020-03-23.",
        date(2020, 2, 19),
        date(2020, 3, 23),
        (),
        STRESS_METHODOLOGY_VERSION,
    ),
    StressScenario(
        "INFLATION_RATE_SHOCK_2022_HIST",
        "2022 inflation and rate shock",
        "HISTORICAL",
        "1.0",
        "Full-year close-to-close proxy returns from 2021-12-31 through 2022-12-30.",
        date(2021, 12, 31),
        date(2022, 12, 30),
        (),
        STRESS_METHODOLOGY_VERSION,
    ),
)

HYPOTHETICAL_SCENARIOS = (
    _hypothetical(
        "EQUITY_BEAR_HYP",
        "Equity bear market",
        "Illustrative broad equity repricing with limited bond diversification.",
        (-0.25, -0.25, -0.25, 0.00, 0.00, 0.05, -0.20, 0.01),
    ),
    _hypothetical(
        "RECESSION_HYP",
        "Recession",
        "Illustrative growth contraction with an investment-grade bond and gold rally.",
        (-0.20, -0.20, -0.20, 0.06, 0.05, 0.07, -0.25, 0.01),
    ),
    _hypothetical(
        "INFLATION_RATE_SHOCK_HYP",
        "Inflation and rate shock",
        "Illustrative simultaneous equity, bond, and real-estate repricing.",
        (-0.12, -0.12, -0.15, -0.10, -0.10, 0.05, -0.18, 0.02),
    ),
    _hypothetical(
        "GLOBAL_RISK_OFF_HYP",
        "Global risk-off",
        "Illustrative international-led sell-off with bond and gold safe-haven gains.",
        (-0.18, -0.15, -0.22, 0.04, 0.04, 0.10, -0.18, 0.01),
    ),
    _hypothetical(
        "CAD_DEPRECIATION_HYP",
        "CAD depreciation",
        "Illustrative CAD-return shock including gains on unhedged foreign and gold exposures.",
        (-0.05, 0.12, 0.10, -0.02, 0.08, 0.10, -0.03, 0.01),
    ),
)

ALL_STRESS_SCENARIOS = HISTORICAL_SCENARIOS + HYPOTHETICAL_SCENARIOS
