"""Deterministic unit tests for band-based rebalancing."""

import numpy as np
import pandas as pd
import pytest

from institutional_portfolio.rebalancing.engine import (
    calculate_drifted_weights,
    portfolio_volatility,
    recommend_rebalance,
)
from institutional_portfolio.rebalancing.models import RebalanceRule


def _rules() -> tuple[RebalanceRule, ...]:
    return (
        RebalanceRule("EQ", 0.60, 0.55, 0.65, 10.0),
        RebalanceRule("FI", 0.40, 0.35, 0.45, 5.0),
    )


def test_drift_weights_reconcile_and_do_not_rebalance_daily() -> None:
    returns = pd.DataFrame({"EQ": [0.10, 0.10], "FI": [0.0, 0.0]})
    current = calculate_drifted_weights(returns, {"EQ": 0.60, "FI": 0.40})
    expected_equity = 0.60 * 1.21 / (0.60 * 1.21 + 0.40)
    assert current["EQ"] == pytest.approx(expected_equity)
    assert sum(current.values()) == pytest.approx(1.0)


def test_no_breach_produces_no_action_and_zero_cost() -> None:
    result = recommend_rebalance({"EQ": 0.65, "FI": 0.35}, _rules())
    assert result.recommendation == "NO_ACTION"
    assert result.breach_count == 0
    assert result.turnover == 0
    assert all(row.action == "HOLD" for row in result.trades)


def test_any_breach_triggers_full_self_financing_reset() -> None:
    result = recommend_rebalance({"EQ": 0.66, "FI": 0.34}, _rules())
    assert result.recommendation == "REBALANCE_TO_TARGET"
    assert result.breach_count == 2
    assert [row.action for row in result.trades] == ["SELL", "BUY"]
    assert sum(row.trade_weight for row in result.trades) == pytest.approx(0.0)
    assert result.turnover == pytest.approx(0.06)
    assert result.estimated_cost == pytest.approx(0.06 * 10 / 10_000 + 0.06 * 5 / 10_000)


def test_volatility_uses_supplied_asset_order() -> None:
    covariance = np.array([[0.04, 0.0], [0.0, 0.01]])
    volatility = portfolio_volatility(covariance, {"EQ": 0.6, "FI": 0.4}, ("EQ", "FI"))
    assert volatility == pytest.approx(np.sqrt(0.6**2 * 0.04 + 0.4**2 * 0.01))


def test_invalid_weights_fail_clearly() -> None:
    with pytest.raises(ValueError, match="sum to one"):
        recommend_rebalance({"EQ": 0.60, "FI": 0.30}, _rules())
