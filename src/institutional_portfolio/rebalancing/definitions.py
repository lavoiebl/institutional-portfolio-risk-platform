"""Governed sleeve-sensitive bands and illustrative trading costs."""

from __future__ import annotations

from collections.abc import Mapping

from institutional_portfolio.rebalancing.models import RebalanceRule

RULE_VERSION = "drift_bands_v1"
METHODOLOGY_VERSION = "annual_drift_full_reset_v3"
DRIFT_OBSERVATIONS = 252
DRIFT_METHOD = "BUY_AND_HOLD_TARGET_WEIGHTS_TRAILING_252_INTERVALS_ASSUMED_RESET"
SNAPSHOT_TYPE = "HYPOTHETICAL_NO_TRADE_DRIFT"
RESULT_TYPE = "HYPOTHETICAL_MONITORING_RECOMMENDATION"

COST_BPS = {
    "XIC": 5.0,
    "VTI": 6.0,
    "XEF": 8.0,
    "ZAG": 4.0,
    "BND": 6.0,
    "CGL": 8.0,
    "XRE": 10.0,
    "CBIL": 2.0,
}


def build_rebalance_rules(
    targets: Mapping[str, float], asset_classes: Mapping[str, str]
) -> tuple[RebalanceRule, ...]:
    """Create symmetric bands using sleeve-specific relative widths and caps."""
    if set(targets) != set(COST_BPS) or set(asset_classes) != set(COST_BPS):
        raise ValueError("Targets and asset classes must exactly cover the governed universe")
    rules: list[RebalanceRule] = []
    for asset_id in COST_BPS:
        target = float(targets[asset_id])
        if not 0 <= target <= 1:
            raise ValueError("Target weights must be within [0, 1]")
        width = _band_width(target, asset_classes[asset_id])
        rules.append(
            RebalanceRule(
                asset_id=asset_id,
                target_weight=target,
                lower_band=max(0.0, target - width),
                upper_band=min(1.0, target + width),
                cost_bps=COST_BPS[asset_id],
            )
        )
    return tuple(rules)


def _band_width(target: float, asset_class_id: str) -> float:
    if target == 0:
        return 0.0
    if asset_class_id == "CASH":
        return 0.01
    if asset_class_id in {"CA_EQ", "US_EQ", "INTL_EQ"}:
        return max(0.015, min(0.03, 0.20 * target))
    if asset_class_id in {"CA_BOND", "GLOBAL_BOND"}:
        return max(0.015, min(0.03, 0.15 * target))
    if asset_class_id in {"GOLD", "REAL_ESTATE"}:
        return max(0.01, min(0.02, 0.20 * target))
    raise ValueError(f"Unsupported asset class for rebalancing: {asset_class_id}")
