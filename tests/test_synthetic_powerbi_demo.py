"""Tests for the synthetic Power BI demonstration package."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pandas as pd
import pytest

from institutional_portfolio.reporting import POWERBI_EXPORT_CONTRACTS

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_synthetic_powerbi_demo.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_synthetic_powerbi_demo", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load synthetic Power BI demo builder")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_synthetic_tables_match_contracts_and_reconcile() -> None:
    module = _load_script()
    tables = module.build_synthetic_tables()

    assert tuple(tables) == tuple(contract.name for contract in POWERBI_EXPORT_CONTRACTS)
    for contract in POWERBI_EXPORT_CONTRACTS:
        assert tuple(tables[contract.name].columns) == contract.columns
        assert not tables[contract.name].empty
        assert not tables[contract.name].duplicated(list(contract.business_key)).any()

    allocations = tables["fact_allocations"]
    assert allocations.groupby("portfolio_id")["weight"].sum().to_dict() == pytest.approx(
        {portfolio_id: 1.0 for portfolio_id in module.PORTFOLIOS}
    )

    contributions = tables["fact_risk_contributions"]
    for _, group in contributions.groupby("portfolio_id"):
        assert float(group["weight"].sum()) == pytest.approx(1.0)
        assert float(group["pct_contribution"].sum()) == pytest.approx(1.0)
        assert float(group["component_contribution"].sum()) == pytest.approx(
            float(group["portfolio_volatility"].iloc[0])
        )

    stress = tables["fact_stress_tests"]
    for _, group in stress.groupby(["scenario_id", "portfolio_id"]):
        assert float(group["contribution"].sum()) == pytest.approx(
            float(group["portfolio_impact"].iloc[0])
        )

    trades = tables["fact_rebalance_trades"]
    runs = tables["fact_rebalance_runs"].set_index("rebalance_run_id")
    assert (runs["weight_as_of_date"] <= runs["assumed_reset_date"]).all()
    assert (runs["assumed_reset_date"] < runs["drift_return_start_date"]).all()
    for run_id, group in trades.groupby("rebalance_run_id"):
        assert float(group["current_weight"].sum()) == pytest.approx(1.0)
        assert float(group["target_weight"].sum()) == pytest.approx(1.0)
        assert float(group["trade_weight"].sum()) == pytest.approx(0.0)
        assert float(group["post_trade_weight"].sum()) == pytest.approx(1.0)
        breach_count = int(group["breach_flag"].sum())
        assert int(runs.loc[run_id, "breach_count"]) == breach_count
        assert str(runs.loc[run_id, "recommendation"]) == (
            "REBALANCE_TO_TARGET" if breach_count else "NO_ACTION"
        )

    var_rows = tables["fact_var_backtests"]
    assert (var_rows["expected_shortfall_loss"] >= var_rows["var_loss"]).all()
    assert (
        var_rows["breach_flag"]
        == (var_rows["realized_return"] < -var_rows["var_loss"])
    ).all()

    assert set(tables["dim_assets"]["provider"]) == {"SYNTHETIC"}
    assert tables["dim_assets"]["asset_name"].str.startswith("Synthetic ").all()
    assert set(tables["fact_daily_returns"]["reporting_currency"]) == {"CAD"}
    assert set(tables["fact_daily_returns"]["sample_mode"]) == {"CORE", "ALL_OBSERVED"}
    assert set(tables["fact_daily_returns"]["source_return_methodology_version"]) == {
        module.METHODOLOGY
    }
    governed_result_types = {
        "HYPOTHETICAL_STATIC_BACKCAST",
        "IN_SAMPLE_OPTIMIZED_BACKCAST",
        "HYPOTHETICAL_RULE_BACKCAST",
        "OBSERVED",
    }
    assert {result_type for _, result_type, _ in module.PORTFOLIOS.values()} <= (
        governed_result_types
    )
    for table_name in (
        "fact_daily_returns",
        "fact_monthly_returns",
        "fact_performance_metrics",
        "fact_drawdowns",
        "fact_rolling_risk",
        "fact_var_backtests",
        "fact_var_backtest_summary",
        "fact_risk_contributions",
        "fact_stress_tests",
        "fact_rebalance_runs",
    ):
        assert set(tables[table_name]["result_type"]) <= governed_result_types
    assert set(tables["fact_var_backtest_summary"]["coverage_status"]) <= {
        "NOT_REJECTED_5_PERCENT",
        "REJECTED_5_PERCENT",
    }
    assert pd.to_datetime(tables["fact_daily_returns"]["return_date"]).max() == pd.Timestamp(
        "2025-12-31"
    )


def test_exports_build_an_isolated_synthetic_dashboard(tmp_path: Path) -> None:
    module = _load_script()
    tables = module.build_synthetic_tables()
    exports = tmp_path / "exports"

    manifest = module._write_exports(tables, exports)
    assert len(manifest["datasets"]) == len(POWERBI_EXPORT_CONTRACTS)
    for contract in POWERBI_EXPORT_CONTRACTS:
        assert (exports / f"{contract.name}.csv").is_file()

    dashboard = tmp_path / "dashboard"
    pbip_path = module._copy_isolated_dashboard(dashboard, exports)
    assert pbip_path.is_file()
    expression = (
        dashboard / "PortfolioRisk.SemanticModel" / "definition" / "expressions.tmdl"
    ).read_text(encoding="utf-8")
    assert str(exports).replace("\\", "\\\\") in expression
    assert "lineageTag:" in expression
    assert "annotation PBI_ResultType = Text" in expression

    title_paths = sorted(
        (dashboard / "PortfolioRisk.Report" / "definition" / "pages").glob(
            "*/visuals/title_*/visual.json"
        )
    )
    assert len(title_paths) == 7
    for title_path in title_paths:
        payload = json.loads(title_path.read_text(encoding="utf-8"))
        text = payload["visual"]["objects"]["general"][0]["properties"]["paragraphs"][0][
            "textRuns"
        ][0]["value"]
        assert text.endswith("SYNTHETIC")
