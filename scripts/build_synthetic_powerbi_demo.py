"""Build deterministic synthetic Power BI inputs and an isolated PBIP demo copy."""

from __future__ import annotations

import hashlib
import json
import math
import shutil
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2

from institutional_portfolio.reporting import POWERBI_EXPORT_CONTRACTS

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DASHBOARD = ROOT / "powerbi" / "dashboard"
DEFAULT_OUTPUT = ROOT / "outputs" / "powerbi_synthetic_demo"
AS_OF_DATE = pd.Timestamp("2025-12-31")
START_DATE = pd.Timestamp("2023-01-03")
ALL_OBSERVED_START = pd.Timestamp("2024-01-02")
METHODOLOGY = "synthetic_demo_v1"
REPORTING_CURRENCY = "CAD"
ANNUALIZATION_FACTOR = 252


@dataclass(frozen=True)
class Asset:
    """One synthetic asset proxy used by the demonstration package."""

    asset_id: str
    ticker: str
    name: str
    asset_class_id: str
    trading_currency: str
    volatility: float
    cost_bps: float


ASSETS = (
    Asset("BND", "BND", "Synthetic US Aggregate Bonds", "FIXED_INCOME", "USD", 0.055, 3.0),
    Asset("CBIL", "CBIL.TO", "Synthetic Canadian Treasury Bills", "CASH", "CAD", 0.012, 2.0),
    Asset("CGL", "CGL.TO", "Synthetic Gold", "REAL_ASSETS", "CAD", 0.145, 8.0),
    Asset("VTI", "VTI", "Synthetic US Equity", "EQUITY", "USD", 0.185, 4.0),
    Asset("XEF", "XEF.TO", "Synthetic International Equity", "EQUITY", "CAD", 0.175, 6.0),
    Asset("XIC", "XIC.TO", "Synthetic Canadian Equity", "EQUITY", "CAD", 0.165, 4.0),
    Asset("XRE", "XRE.TO", "Synthetic Canadian REITs", "REAL_ASSETS", "CAD", 0.195, 10.0),
    Asset("ZAG", "ZAG.TO", "Synthetic Canadian Aggregate Bonds", "FIXED_INCOME", "CAD", 0.050, 3.0),
)

PORTFOLIOS: dict[str, tuple[str, str, dict[str, float]]] = {
    "POLICY_V1": (
        "Synthetic Policy Portfolio",
        "HYPOTHETICAL_STATIC_BACKCAST",
        {"BND": 0.10, "CBIL": 0.05, "CGL": 0.05, "VTI": 0.20, "XEF": 0.15,
         "XIC": 0.20, "XRE": 0.05, "ZAG": 0.20},
    ),
    "BENCHMARK_60_40_V1": (
        "Synthetic 60/40 Benchmark",
        "HYPOTHETICAL_STATIC_BACKCAST",
        {"BND": 0.10, "CBIL": 0.00, "CGL": 0.00, "VTI": 0.25, "XEF": 0.15,
         "XIC": 0.20, "XRE": 0.00, "ZAG": 0.30},
    ),
    "RISK_PARITY_V2": (
        "Synthetic Risk Parity",
        "IN_SAMPLE_OPTIMIZED_BACKCAST",
        {"BND": 0.2360, "CBIL": 0.0002, "CGL": 0.0755, "VTI": 0.0757,
         "XEF": 0.0853, "XIC": 0.0940, "XRE": 0.1090, "ZAG": 0.3243},
    ),
    "MINIMUM_VOLATILITY_V2": (
        "Synthetic Minimum Volatility",
        "IN_SAMPLE_OPTIMIZED_BACKCAST",
        {"BND": 0.20, "CBIL": 0.10, "CGL": 0.0092, "VTI": 0.05, "XEF": 0.0520,
         "XIC": 0.1480, "XRE": 0.0408, "ZAG": 0.40},
    ),
    "STRESS_RESILIENT_V1": (
        "Synthetic Stress Resilient",
        "HYPOTHETICAL_RULE_BACKCAST",
        {"BND": 0.10, "CBIL": 0.10, "CGL": 0.15, "VTI": 0.13, "XEF": 0.10,
         "XIC": 0.12, "XRE": 0.05, "ZAG": 0.25},
    ),
}

ASSET_CLASSES = (
    ("CASH", "Cash", "Synthetic short-term liquidity proxy"),
    ("EQUITY", "Public Equity", "Synthetic Canadian, US, and international equities"),
    ("FIXED_INCOME", "Fixed Income", "Synthetic Canadian and US aggregate bonds"),
    ("REAL_ASSETS", "Real Assets", "Synthetic gold and listed real estate"),
)

SCENARIOS = (
    ("COVID_SYN", "Synthetic COVID-style sell-off", "HISTORICAL", "2020-02-19", "2020-03-23",
     {"BND": 0.025, "CBIL": 0.001, "CGL": -0.035, "VTI": -0.30, "XEF": -0.28,
      "XIC": -0.32, "XRE": -0.36, "ZAG": 0.015}),
    ("INFLATION_2022_SYN", "Synthetic inflation/rate shock", "HISTORICAL",
     "2021-12-31", "2022-12-30",
     {"BND": -0.13, "CBIL": 0.02, "CGL": 0.03, "VTI": -0.14, "XEF": -0.12,
      "XIC": -0.06, "XRE": -0.18, "ZAG": -0.12}),
    ("EQUITY_BEAR_SYN", "Illustrative equity bear", "HYPOTHETICAL", "", "",
     {"BND": 0.04, "CBIL": 0.01, "CGL": 0.05, "VTI": -0.30, "XEF": -0.28,
      "XIC": -0.27, "XRE": -0.22, "ZAG": 0.03}),
    ("RECESSION_SYN", "Illustrative recession", "HYPOTHETICAL", "", "",
     {"BND": 0.06, "CBIL": 0.01, "CGL": 0.04, "VTI": -0.20, "XEF": -0.19,
      "XIC": -0.18, "XRE": -0.25, "ZAG": 0.05}),
    ("RATE_SHOCK_SYN", "Illustrative inflation/rate shock", "HYPOTHETICAL", "", "",
     {"BND": -0.12, "CBIL": 0.015, "CGL": 0.08, "VTI": -0.12, "XEF": -0.11,
      "XIC": -0.09, "XRE": -0.20, "ZAG": -0.11}),
    ("GLOBAL_RISK_OFF_SYN", "Illustrative global risk-off", "HYPOTHETICAL", "", "",
     {"BND": 0.05, "CBIL": 0.01, "CGL": 0.10, "VTI": -0.24, "XEF": -0.27,
      "XIC": -0.22, "XRE": -0.28, "ZAG": 0.04}),
    ("CAD_DEPRECIATION_SYN", "Illustrative CAD depreciation", "HYPOTHETICAL", "", "",
     {"BND": 0.09, "CBIL": 0.01, "CGL": 0.12, "VTI": 0.10, "XEF": 0.04,
      "XIC": -0.05, "XRE": -0.04, "ZAG": 0.01}),
)


def _safe_output(path: Path) -> Path:
    output = path.resolve()
    outputs_root = (ROOT / "outputs").resolve()
    if output == outputs_root or outputs_root not in output.parents:
        raise ValueError(f"Synthetic demo output must remain under {outputs_root}")
    return output


def _portfolio_returns() -> pd.DataFrame:
    dates = pd.bdate_range(START_DATE, AS_OF_DATE)
    i = np.arange(len(dates), dtype=float)
    market = (
        0.00025
        + 0.0050 * np.sin(i * 0.167)
        + 0.0028 * np.cos(i * 0.041)
        + 0.0015 * np.sin(i * 0.537)
    )
    market[182:187] -= np.array([0.012, 0.021, 0.028, 0.018, 0.010])
    market[438:443] -= np.array([0.009, 0.016, 0.022, 0.013, 0.007])
    benchmark = market + 0.0010 * np.cos(i * 0.293)
    series = {
        "BENCHMARK_60_40_V1": benchmark,
        "POLICY_V1": 0.92 * benchmark + 0.00005 + 0.0007 * np.cos(i * 0.119),
        "RISK_PARITY_V2": 0.69 * benchmark + 0.00004 + 0.0008 * np.sin(i * 0.127),
        "MINIMUM_VOLATILITY_V2": (
            0.50 * benchmark + 0.000035 + 0.00055 * np.cos(i * 0.151)
        ),
        "STRESS_RESILIENT_V1": (
            0.64 * benchmark + 0.00006 + 0.00075 * np.sin(i * 0.103)
        ),
    }
    return pd.DataFrame(series, index=dates).clip(lower=-0.12, upper=0.12)


def _base_dimensions() -> dict[str, pd.DataFrame]:
    portfolios = []
    for portfolio_id, (name, result_type, _) in PORTFOLIOS.items():
        portfolios.append(
            {
                "portfolio_id": portfolio_id,
                "portfolio_name": name,
                "version": "1.0",
                "construction_method": result_type,
                "benchmark_portfolio_id": (
                    "" if portfolio_id == "BENCHMARK_60_40_V1" else "BENCHMARK_60_40_V1"
                ),
                "base_currency": REPORTING_CURRENCY,
                "methodology_version": METHODOLOGY,
                "is_active": True,
            }
        )
    assets = [
        {
            "asset_id": asset.asset_id,
            "ticker": asset.ticker,
            "asset_name": asset.name,
            "asset_class_id": asset.asset_class_id,
            "trading_currency": asset.trading_currency,
            "provider": "SYNTHETIC",
            "provider_symbol": f"SYN_{asset.asset_id}",
            "is_active": True,
        }
        for asset in ASSETS
    ]
    scenario_rows = [
        {
            "scenario_id": scenario_id,
            "scenario_name": name,
            "scenario_type": scenario_type,
            "version": "1.0",
            "description": "Synthetic demonstration scenario; not an observed investment result.",
            "historical_start_date": start,
            "historical_end_date": end,
            "reporting_currency": REPORTING_CURRENCY,
            "calculation_method": "synthetic fixed-weight arithmetic contribution",
            "methodology_version": METHODOLOGY,
        }
        for scenario_id, name, scenario_type, start, end, _ in SCENARIOS
    ]
    calendar = pd.date_range(START_DATE, AS_OF_DATE)
    dim_dates = pd.DataFrame({"calendar_date": calendar})
    dim_dates["year"] = calendar.year
    dim_dates["quarter_number"] = calendar.quarter
    dim_dates["quarter_label"] = "Q" + dim_dates["quarter_number"].astype(str)
    dim_dates["month_number"] = calendar.month
    dim_dates["month_name"] = calendar.month_name()
    dim_dates["year_month"] = calendar.strftime("%Y-%m")
    dim_dates["month_start"] = calendar.to_period("M").to_timestamp()
    dim_dates["is_month_end"] = calendar.is_month_end
    return {
        "dim_portfolios": pd.DataFrame(portfolios),
        "dim_asset_classes": pd.DataFrame(
            ASSET_CLASSES, columns=["asset_class_id", "name", "description"]
        ),
        "dim_assets": pd.DataFrame(assets),
        "dim_scenarios": pd.DataFrame(scenario_rows),
        "dim_dates": dim_dates,
    }


def _allocation_rows() -> pd.DataFrame:
    rows = []
    for portfolio_id, (_, result_type, weights) in PORTFOLIOS.items():
        for asset_id, weight in weights.items():
            if weight:
                rows.append(
                    {
                        "portfolio_id": portfolio_id,
                        "effective_date": AS_OF_DATE,
                        "asset_id": asset_id,
                        "weight": weight,
                        "weight_type": f"SYNTHETIC_{result_type}",
                        "base_currency": REPORTING_CURRENCY,
                        "methodology_version": METHODOLOGY,
                    }
                )
    return pd.DataFrame(rows)


def _lineage(portfolio_id: str) -> dict[str, object]:
    return {
        "reporting_currency": REPORTING_CURRENCY,
        "result_type": PORTFOLIOS[portfolio_id][1],
        "weight_as_of_date": AS_OF_DATE,
        "rebalancing_assumption": "Synthetic constant-weight demonstration",
    }


def _performance_tables(
    returns: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    daily_rows: list[dict[str, object]] = []
    monthly_rows: list[dict[str, object]] = []
    metric_rows: list[dict[str, object]] = []
    benchmark = returns["BENCHMARK_60_40_V1"]
    for sample_mode, start in (("CORE", START_DATE), ("ALL_OBSERVED", ALL_OBSERVED_START)):
        sample = returns.loc[start:]
        sample_benchmark = benchmark.loc[start:]
        for portfolio_id in PORTFOLIOS:
            values = sample[portfolio_id]
            lineage = _lineage(portfolio_id)
            for return_date, value in values.items():
                benchmark_value = float(sample_benchmark.loc[return_date])
                daily_rows.append(
                    {
                        "portfolio_id": portfolio_id,
                        "benchmark_portfolio_id": "BENCHMARK_60_40_V1",
                        "return_date": return_date,
                        "portfolio_return": float(value),
                        "benchmark_return": benchmark_value,
                        "active_return": float(value) - benchmark_value,
                        **lineage,
                        "sample_mode": sample_mode,
                        "source_return_methodology_version": METHODOLOGY,
                        "methodology_version": METHODOLOGY,
                    }
                )
            monthly = (1.0 + values).groupby(values.index.to_period("M")).prod() - 1.0
            benchmark_monthly = (
                (1.0 + sample_benchmark).groupby(sample_benchmark.index.to_period("M")).prod()
                - 1.0
            )
            for month, value in monthly.items():
                monthly_rows.append(
                    {
                        "portfolio_id": portfolio_id,
                        "month_start": month.to_timestamp(),
                        "portfolio_return": float(value),
                        "benchmark_return": float(benchmark_monthly.loc[month]),
                        **lineage,
                        "sample_mode": sample_mode,
                        "source_return_methodology_version": METHODOLOGY,
                        "methodology_version": METHODOLOGY,
                    }
                )
            total_return = float((1.0 + values).prod() - 1.0)
            annualized_return = float((1.0 + total_return) ** (252.0 / len(values)) - 1.0)
            volatility = float(values.std(ddof=1) * math.sqrt(252.0))
            downside = float(
                math.sqrt(float(np.mean(np.minimum(values.to_numpy(), 0.0) ** 2)) * 252.0)
            )
            active = values - sample_benchmark
            active_return = float(active.mean() * 252.0)
            tracking_error = float(active.std(ddof=1) * math.sqrt(252.0))
            metrics = (
                ("TOTAL_RETURN", total_return, "DECIMAL"),
                ("ANNUALIZED_RETURN", annualized_return, "DECIMAL"),
                ("ANNUALIZED_VOLATILITY", volatility, "DECIMAL"),
                ("DOWNSIDE_DEVIATION", downside, "DECIMAL"),
                ("SHARPE_RATIO", (annualized_return - 0.02) / volatility, "RATIO"),
                ("SORTINO_RATIO", (annualized_return - 0.02) / downside, "RATIO"),
                ("ANNUALIZED_ACTIVE_RETURN", active_return, "DECIMAL"),
                ("TRACKING_ERROR", tracking_error, "DECIMAL"),
                (
                    "INFORMATION_RATIO",
                    0.0 if tracking_error == 0.0 else active_return / tracking_error,
                    "RATIO",
                ),
            )
            for metric_name, metric_value, metric_unit in metrics:
                metric_rows.append(
                    {
                        "portfolio_id": portfolio_id,
                        "benchmark_portfolio_id": "BENCHMARK_60_40_V1",
                        "as_of_date": AS_OF_DATE,
                        "sample_start_date": values.index[0],
                        "observation_count": len(values),
                        "sample_mode": sample_mode,
                        **lineage,
                        "metric_name": metric_name,
                        "metric_value": metric_value,
                        "metric_unit": metric_unit,
                        "annualization_factor": ANNUALIZATION_FACTOR,
                        "risk_free_series_id": "SYNTHETIC_CAD_RATE",
                        "source_return_methodology_version": METHODOLOGY,
                        "methodology_version": METHODOLOGY,
                    }
                )
    return pd.DataFrame(daily_rows), pd.DataFrame(monthly_rows), pd.DataFrame(metric_rows)


def _risk_tables(
    returns: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    drawdown_rows: list[dict[str, object]] = []
    rolling_rows: list[dict[str, object]] = []
    var_rows: list[dict[str, object]] = []
    summary_rows: list[dict[str, object]] = []
    benchmark = returns["BENCHMARK_60_40_V1"]
    for sample_mode, start in (("CORE", START_DATE), ("ALL_OBSERVED", ALL_OBSERVED_START)):
        sample = returns.loc[start:]
        sample_benchmark = benchmark.loc[start:]
        for portfolio_id in PORTFOLIOS:
            values = sample[portfolio_id]
            lineage = _lineage(portfolio_id)
            wealth = (1.0 + values).cumprod()
            running_peak = wealth.cummax()
            drawdown = wealth / running_peak - 1.0
            peak_dates: list[pd.Timestamp] = []
            current_peak_date = values.index[0]
            current_peak = -math.inf
            for drawdown_date, wealth_value in wealth.items():
                if float(wealth_value) >= current_peak:
                    current_peak = float(wealth_value)
                    current_peak_date = drawdown_date
                peak_dates.append(current_peak_date)
            for row_number, drawdown_date in enumerate(values.index):
                drawdown_rows.append(
                    {
                        "portfolio_id": portfolio_id,
                        "drawdown_date": drawdown_date,
                        "wealth_index": float(wealth.iloc[row_number]),
                        "running_peak": float(running_peak.iloc[row_number]),
                        "drawdown": float(drawdown.iloc[row_number]),
                        "peak_date": peak_dates[row_number],
                        "recovery_date": (
                            drawdown_date.strftime("%Y-%m-%d")
                            if math.isclose(float(drawdown.iloc[row_number]), 0.0)
                            else ""
                        ),
                        **lineage,
                        "sample_mode": sample_mode,
                        "source_methodology_version": METHODOLOGY,
                        "methodology_version": METHODOLOGY,
                    }
                )
            for window in (63, 252):
                for position in range(window - 1, len(values)):
                    window_values = values.iloc[position - window + 1 : position + 1]
                    window_benchmark = sample_benchmark.iloc[
                        position - window + 1 : position + 1
                    ]
                    active = window_values - window_benchmark
                    rolling_metrics = (
                        (
                            "ANNUALIZED_VOLATILITY",
                            float(window_values.std(ddof=1) * math.sqrt(252.0)),
                            "DECIMAL",
                        ),
                        (
                            "DOWNSIDE_DEVIATION",
                            float(
                                math.sqrt(
                                    np.mean(np.minimum(window_values.to_numpy(), 0.0) ** 2)
                                    * 252.0
                                )
                            ),
                            "DECIMAL",
                        ),
                        (
                            "TRACKING_ERROR",
                            float(active.std(ddof=1) * math.sqrt(252.0)),
                            "DECIMAL",
                        ),
                        (
                            "BETA",
                            float(
                                0.0
                                if window_benchmark.var(ddof=1) == 0.0
                                else np.cov(window_values, window_benchmark, ddof=1)[0, 1]
                                / window_benchmark.var(ddof=1)
                            ),
                            "RATIO",
                        ),
                    )
                    for metric_name, metric_value, metric_unit in rolling_metrics:
                        rolling_rows.append(
                            {
                                "portfolio_id": portfolio_id,
                                "metric_date": values.index[position],
                                "window_days": window,
                                "metric_name": metric_name,
                                "metric_value": metric_value,
                                "metric_unit": metric_unit,
                                "annualization_factor": ANNUALIZATION_FACTOR,
                                **lineage,
                                "sample_mode": sample_mode,
                                "source_methodology_version": METHODOLOGY,
                                "methodology_version": METHODOLOGY,
                            }
                        )
            portfolio_var_rows: list[dict[str, object]] = []
            for position in range(252, len(values)):
                history = values.iloc[position - 252 : position].to_numpy()
                quantile = float(np.quantile(history, 0.05, method="linear"))
                tail = history[history <= quantile]
                var_loss = max(-quantile, 0.0)
                es_loss = max(-float(tail.mean()), var_loss)
                realized_return = float(values.iloc[position])
                record = {
                    "portfolio_id": portfolio_id,
                    "forecast_date": values.index[position],
                    "model_name": "SYNTHETIC_HISTORICAL_VAR",
                    "confidence_level": 0.95,
                    "horizon_days": 1,
                    "realized_return": realized_return,
                    "realized_loss": max(-realized_return, 0.0),
                    "var_loss": var_loss,
                    "expected_shortfall_loss": es_loss,
                    "breach_flag": realized_return < -var_loss,
                    **lineage,
                    "sample_mode": sample_mode,
                    "source_var_methodology": METHODOLOGY,
                    "source_performance_methodology": METHODOLOGY,
                    "methodology_version": METHODOLOGY,
                }
                var_rows.append(record)
                portfolio_var_rows.append(record)
            observed = sum(bool(row["breach_flag"]) for row in portfolio_var_rows)
            observations = len(portfolio_var_rows)
            observed_rate = observed / observations
            expected_rate = 0.05
            if observed in {0, observations}:
                lr_stat = 0.0 if math.isclose(observed_rate, expected_rate) else 99.0
            else:
                null_log_likelihood = (
                    observed * math.log(expected_rate)
                    + (observations - observed) * math.log(1.0 - expected_rate)
                )
                actual_log_likelihood = (
                    observed * math.log(observed_rate)
                    + (observations - observed) * math.log(1.0 - observed_rate)
                )
                lr_stat = max(0.0, -2.0 * (null_log_likelihood - actual_log_likelihood))
            p_value = float(chi2.sf(lr_stat, 1))
            breach_losses = [
                float(row["realized_loss"])
                for row in portfolio_var_rows
                if bool(row["breach_flag"])
            ]
            summary_rows.append(
                {
                    "portfolio_id": portfolio_id,
                    "first_forecast_date": portfolio_var_rows[0]["forecast_date"],
                    "last_forecast_date": portfolio_var_rows[-1]["forecast_date"],
                    "model_name": "SYNTHETIC_HISTORICAL_VAR",
                    "confidence_level": 0.95,
                    "horizon_days": 1,
                    "observations": observations,
                    "expected_breaches": observations * expected_rate,
                    "observed_breaches": observed,
                    "expected_breach_rate": expected_rate,
                    "observed_breach_rate": observed_rate,
                    "kupiec_lr_statistic": lr_stat,
                    "kupiec_p_value": p_value,
                    "coverage_status": (
                        "REJECTED_5_PERCENT"
                        if p_value < 0.05
                        else "NOT_REJECTED_5_PERCENT"
                    ),
                    "average_var_loss": float(
                        np.mean([float(row["var_loss"]) for row in portfolio_var_rows])
                    ),
                    "average_expected_shortfall_loss": float(
                        np.mean(
                            [
                                float(row["expected_shortfall_loss"])
                                for row in portfolio_var_rows
                            ]
                        )
                    ),
                    "average_breach_loss": float(np.mean(breach_losses)) if breach_losses else 0.0,
                    "maximum_realized_loss": max(
                        float(row["realized_loss"]) for row in portfolio_var_rows
                    ),
                    **lineage,
                    "sample_mode": sample_mode,
                    "source_var_methodology": METHODOLOGY,
                    "source_performance_methodology": METHODOLOGY,
                    "methodology_version": METHODOLOGY,
                }
            )
    return (
        pd.DataFrame(drawdown_rows),
        pd.DataFrame(rolling_rows),
        pd.DataFrame(var_rows),
        pd.DataFrame(summary_rows),
    )


def _risk_contributions() -> pd.DataFrame:
    asset_volatility = {asset.asset_id: asset.volatility for asset in ASSETS}
    rows: list[dict[str, object]] = []
    for portfolio_id, (_, result_type, weights) in PORTFOLIOS.items():
        raw = {
            asset_id: weight * asset_volatility[asset_id]
            for asset_id, weight in weights.items()
        }
        total_raw = sum(raw.values())
        portfolio_volatility = 0.055 + 0.60 * total_raw
        for asset in ASSETS:
            pct = raw[asset.asset_id] / total_raw
            component = portfolio_volatility * pct
            weight = weights[asset.asset_id]
            rows.append(
                {
                    "portfolio_id": portfolio_id,
                    "as_of_date": AS_OF_DATE,
                    "asset_id": asset.asset_id,
                    "weight": weight,
                    "marginal_contribution": (
                        component / weight if weight else asset.volatility * 0.25
                    ),
                    "component_contribution": component,
                    "pct_contribution": pct,
                    "portfolio_volatility": portfolio_volatility,
                    "observation_count": 504,
                    "sample_start_date": pd.bdate_range(end=AS_OF_DATE, periods=504)[0],
                    "lookback_observations": 504,
                    "diagonal_shrinkage": 0.25,
                    "annualization_factor": ANNUALIZATION_FACTOR,
                    "reporting_currency": REPORTING_CURRENCY,
                    "result_type": result_type,
                    "weight_as_of_date": AS_OF_DATE,
                    "sample_mode": "CORE",
                    "source_methodology_version": METHODOLOGY,
                    "methodology_version": METHODOLOGY,
                }
            )
    return pd.DataFrame(rows)


def _stress_tests() -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for scenario_id, _, scenario_type, _, _, shocks in SCENARIOS:
        for portfolio_id, (_, result_type, weights) in PORTFOLIOS.items():
            portfolio_impact = sum(weights[asset_id] * shock for asset_id, shock in shocks.items())
            for asset in ASSETS:
                rows.append(
                    {
                        "scenario_id": scenario_id,
                        "portfolio_id": portfolio_id,
                        "asset_id": asset.asset_id,
                        "weight": weights[asset.asset_id],
                        "asset_impact": shocks[asset.asset_id],
                        "contribution": weights[asset.asset_id] * shocks[asset.asset_id],
                        "portfolio_impact": portfolio_impact,
                        "impact_type": (
                            "SYNTHETIC_HISTORICAL_STYLE"
                            if scenario_type == "HISTORICAL"
                            else "ILLUSTRATIVE_HYPOTHETICAL"
                        ),
                        "reporting_currency": REPORTING_CURRENCY,
                        "result_type": result_type,
                        "weight_as_of_date": AS_OF_DATE,
                        "sample_mode": "CORE",
                        "source_methodology_version": METHODOLOGY,
                        "calculation_method": "synthetic fixed-weight arithmetic contribution",
                        "methodology_version": METHODOLOGY,
                    }
                )
    return pd.DataFrame(rows)


def _rebalancing() -> tuple[pd.DataFrame, pd.DataFrame]:
    run_rows: list[dict[str, object]] = []
    trade_rows: list[dict[str, object]] = []
    asset_costs = {asset.asset_id: asset.cost_bps for asset in ASSETS}
    for portfolio_id, (_, result_type, targets) in PORTFOLIOS.items():
        current = dict(targets)
        if portfolio_id == "BENCHMARK_60_40_V1":
            current["ZAG"] -= 0.06
            current["XIC"] += 0.03
            current["VTI"] += 0.03
        run_id = f"SYNTHETIC_{portfolio_id}_20251231"
        rebalance_required = any(
            current[asset_id] < max(0.0, target - max(0.015, target * 0.15))
            or current[asset_id] > min(1.0, target + max(0.015, target * 0.15))
            for asset_id, target in targets.items()
        )
        trade_records: list[dict[str, object]] = []
        for asset in ASSETS:
            target = targets[asset.asset_id]
            band = max(0.015, target * 0.15)
            lower = max(0.0, target - band)
            upper = min(1.0, target + band)
            current_weight = current[asset.asset_id]
            breach = current_weight < lower or current_weight > upper
            trade_weight = target - current_weight if rebalance_required else 0.0
            record = {
                "rebalance_run_id": run_id,
                "portfolio_id": portfolio_id,
                "asset_id": asset.asset_id,
                "current_weight": current_weight,
                "target_weight": target,
                "lower_band": lower,
                "upper_band": upper,
                "breach_flag": breach,
                "trade_weight": trade_weight,
                "post_trade_weight": current_weight + trade_weight,
                "action": (
                    "BUY"
                    if trade_weight > 0.0
                    else "SELL"
                    if trade_weight < 0.0
                    else "HOLD"
                ),
                "estimated_cost": abs(trade_weight) * asset_costs[asset.asset_id] / 10_000.0,
                "cost_bps": asset_costs[asset.asset_id],
                "reporting_currency": REPORTING_CURRENCY,
                "methodology_version": METHODOLOGY,
            }
            trade_rows.append(record)
            trade_records.append(record)
        turnover = 0.5 * sum(abs(float(row["trade_weight"])) for row in trade_records)
        estimated_cost = sum(float(row["estimated_cost"]) for row in trade_records)
        breach_count = sum(bool(row["breach_flag"]) for row in trade_records)
        drift_return_start = pd.bdate_range(end=AS_OF_DATE, periods=252)[0]
        run_rows.append(
            {
                "rebalance_run_id": run_id,
                "portfolio_id": portfolio_id,
                "as_of_date": AS_OF_DATE,
                "status": "PROPOSED",
                "recommendation": "REBALANCE_TO_TARGET" if breach_count else "NO_ACTION",
                "rule_version": "synthetic_bands_v1",
                "assumed_reset_date": drift_return_start - pd.offsets.BDay(1),
                "drift_return_start_date": drift_return_start,
                "drift_observation_count": 252,
                "snapshot_type": "SYNTHETIC_MODELED_CURRENT_WEIGHTS",
                "sample_mode": "CORE",
                "result_type": result_type,
                "weight_as_of_date": pd.Timestamp("2016-01-01"),
                "source_methodology_version": METHODOLOGY,
                "drift_method": "synthetic deterministic drift",
                "breach_count": breach_count,
                "turnover": turnover,
                "estimated_cost": estimated_cost,
                "pre_trade_volatility": 0.095 if breach_count else 0.075,
                "post_trade_volatility": 0.089 if breach_count else 0.075,
                "covariance_lookback": 504,
                "covariance_shrinkage": 0.25,
                "annualization_factor": ANNUALIZATION_FACTOR,
                "reporting_currency": REPORTING_CURRENCY,
                "methodology_version": METHODOLOGY,
            }
        )
    return pd.DataFrame(run_rows), pd.DataFrame(trade_rows)


def build_synthetic_tables() -> dict[str, pd.DataFrame]:
    """Return all 17 deterministic synthetic export tables."""
    returns = _portfolio_returns()
    daily, monthly, metrics = _performance_tables(returns)
    drawdowns, rolling, var_rows, var_summary = _risk_tables(returns)
    rebalance_runs, rebalance_trades = _rebalancing()
    tables = {
        **_base_dimensions(),
        "fact_allocations": _allocation_rows(),
        "fact_daily_returns": daily,
        "fact_monthly_returns": monthly,
        "fact_performance_metrics": metrics,
        "fact_drawdowns": drawdowns,
        "fact_rolling_risk": rolling,
        "fact_var_backtests": var_rows,
        "fact_var_backtest_summary": var_summary,
        "fact_risk_contributions": _risk_contributions(),
        "fact_stress_tests": _stress_tests(),
        "fact_rebalance_runs": rebalance_runs,
        "fact_rebalance_trades": rebalance_trades,
    }
    expected = {contract.name for contract in POWERBI_EXPORT_CONTRACTS}
    if set(tables) != expected:
        raise ValueError(f"Synthetic table contract mismatch: {set(tables) ^ expected}")
    for contract in POWERBI_EXPORT_CONTRACTS:
        tables[contract.name] = tables[contract.name].loc[:, contract.columns]
    return tables


def _write_exports(tables: dict[str, pd.DataFrame], export_folder: Path) -> dict[str, object]:
    export_folder.mkdir(parents=True, exist_ok=True)
    datasets = []
    for contract in POWERBI_EXPORT_CONTRACTS:
        frame = tables[contract.name].loc[:, contract.columns].copy()
        if frame.empty:
            raise ValueError(f"Synthetic table is empty: {contract.name}")
        frame = frame.sort_values(list(contract.order_by), kind="stable")
        output_path = export_folder / f"{contract.name}.csv"
        frame.to_csv(output_path, index=False, date_format="%Y-%m-%d", lineterminator="\n")
        datasets.append(
            {
                "column_count": len(contract.columns),
                "content_sha256": hashlib.sha256(output_path.read_bytes()).hexdigest(),
                "name": contract.name,
                "row_count": len(frame),
            }
        )
    manifest = {
        "as_of_date": AS_OF_DATE.strftime("%Y-%m-%d"),
        "datasets": datasets,
        "demo_type": "SYNTHETIC_DEMONSTRATION_ONLY",
        "methodology_version": METHODOLOGY,
        "quality_status": "PASS",
        "warning": "Synthetic figures are not observed investment results or forecasts.",
    }
    (export_folder / "synthetic_demo_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return manifest


def _label_dashboard_titles(dashboard_folder: Path) -> None:
    """Label all isolated report pages as synthetic presentation assets."""
    title_paths = sorted(
        (dashboard_folder / "PortfolioRisk.Report" / "definition" / "pages").glob(
            "*/visuals/title_*/visual.json"
        )
    )
    if len(title_paths) != 7:
        raise ValueError(f"Expected seven title visuals, found {len(title_paths)}")
    for title_path in title_paths:
        payload = json.loads(title_path.read_text(encoding="utf-8"))
        paragraphs = payload["visual"]["objects"]["general"][0]["properties"]["paragraphs"]
        run = paragraphs[0]["textRuns"][0]
        base_title = run["value"].split(" — SYNTHETIC", maxsplit=1)[0]
        run["value"] = f"{base_title} — SYNTHETIC"
        run["textStyle"]["fontSize"] = "16pt"
        payload["position"]["width"] = 1160
        title_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )


def _copy_isolated_dashboard(dashboard_folder: Path, export_folder: Path) -> Path:
    shutil.copytree(
        SOURCE_DASHBOARD,
        dashboard_folder,
        ignore=shutil.ignore_patterns(".pbi"),
    )
    expression_path = (
        dashboard_folder
        / "PortfolioRisk.SemanticModel"
        / "definition"
        / "expressions.tmdl"
    )
    export_text = str(export_folder).replace("\\", "\\\\")
    expression = expression_path.read_text(encoding="utf-8")
    placeholder = r"<PROJECT_ROOT>\data\powerbi_exports"
    if placeholder not in expression:
        raise ValueError("Tracked Power BI export-folder placeholder is missing")
    expression_path.write_text(
        expression.replace(placeholder, export_text),
        encoding="utf-8",
        newline="\n",
    )
    _label_dashboard_titles(dashboard_folder)
    return dashboard_folder / "PortfolioRisk.pbip"


def build_demo(output_folder: Path = DEFAULT_OUTPUT) -> tuple[Path, dict[str, object]]:
    """Build the ignored synthetic exports and isolated dashboard copy."""
    output = _safe_output(output_folder)
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    export_folder = output / "exports"
    dashboard_folder = output / "dashboard"
    manifest = _write_exports(build_synthetic_tables(), export_folder)
    pbip_path = _copy_isolated_dashboard(dashboard_folder, export_folder)
    return pbip_path, manifest


def main() -> None:
    """Build the deterministic synthetic demonstration package."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    pbip_path, manifest = build_demo(args.output)
    rows = sum(int(dataset["row_count"]) for dataset in manifest["datasets"])
    print(
        f"Synthetic Power BI demo built: datasets={len(manifest['datasets'])}, "
        f"rows={rows}, pbip={pbip_path}"
    )


if __name__ == "__main__":
    main()
