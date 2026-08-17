# Institutional Multi-Asset Portfolio Review

**As of:** 2026-07-17 | **Reporting currency:** CAD | **Primary benchmark:** Diversified 60/40 Benchmark | **Annualization:** 252 trading days

> Decision-use statement: results are historical backcasts or model estimates, not forecasts. Optimized portfolios are in-sample. Stress tests are observed historical windows or explicitly hypothetical shocks. The rebalancing result is a proposed, unexecuted monitoring recommendation.

## 1. Executive summary

The core sample runs from 2016-01-06 through 2026-07-17 (2,593 daily observations). On that common history, the policy portfolio produced a 8.30% annualized return at 9.77% volatility versus 8.15% and 10.21% for 60/40. Its Sharpe ratio was 0.67 versus 0.63.

Defensive had the highest core-sample Sharpe ratio (0.71); Minimum volatility had the lowest volatility (6.43%). These comparisons are descriptive, and the optimized portfolios benefit from in-sample estimation.

The policy portfolio's latest one-day 95% historical VaR was 0.86% and expected shortfall was 1.16%. The proposed 60/40 rebalance is triggered by ZAG.TO at 26.50%, below its 27.00% lower band; full reset implies 4.24% one-way turnover and 0.42 bps of portfolio NAV in estimated transaction cost.

## 2. Portfolio universe

| Portfolio | Construction | Evidence label | Weight date |
|---|---|---|---|
| Diversified 60/40 Benchmark | Static 60/40 | Hypothetical static backcast | 2016-01-01 |
| Institutional Policy Portfolio | Static diversified policy | Hypothetical static backcast | 2016-01-01 |
| Constrained Risk-Parity Portfolio | Constrained equal risk contribution | In-sample optimized backcast | 2026-07-17 |
| Constrained Minimum-Volatility Portfolio | Constrained minimum volatility | In-sample optimized backcast | 2026-07-17 |
| Defensive Stress-Resilient Portfolio | Fixed defensive sleeve rule | Hypothetical rules-based backcast | 2026-07-17 |

The eight-asset universe spans Canadian, US, and international equities; Canadian and US bonds; gold; Canadian REITs; and Canadian T-bills. All weights are long-only and sum to 100%. Results are translated into CAD total returns.

## 3. Portfolio construction approach

- **60/40 benchmark:** static 60% equity and 40% fixed income policy comparator.
- **Policy:** static diversified allocation adding gold, real estate, and cash.
- **Risk parity:** constrained equal-risk-contribution solution using a 504-observation covariance estimate with 25% diagonal shrinkage.
- **Minimum volatility:** constrained optimizer using the same covariance convention; this is an in-sample construction, not an investable backtest.
- **Defensive:** fixed, rules-based defensive sleeves selected before the reported comparison; it is not a forecast or an optimized stress hedge.

## 4. Portfolio comparison

| Portfolio | Ann. return | Ann. vol. | Sharpe | Max drawdown |
|---|---:|---:|---:|---:|
| 60/40 | 8.15% | 10.21% | 0.63 | -21.23% |
| Policy | 8.30% | 9.77% | 0.67 | -21.12% |
| Risk parity | 5.93% | 7.50% | 0.55 | -16.78% |
| Minimum volatility | 4.94% | 6.43% | 0.48 | -14.99% |
| Defensive | 7.35% | 7.73% | 0.71 | -16.87% |

Core-sample results are hypothetical constant-weight backcasts from 2016-01-06 to 2026-07-17. The policy portfolio modestly improved both return and volatility versus 60/40, while risk parity and minimum volatility traded return for materially lower realized risk. The defensive portfolio delivered the strongest risk-adjusted outcome in this sample.

## 5. Benchmark-relative performance

| Portfolio | Active return | Tracking error | Information ratio |
|---|---:|---:|---:|
| Policy | 0.09% | 1.27% | 0.07 |
| Risk parity | -2.32% | 4.61% | -0.50 |
| Minimum volatility | -3.34% | 5.14% | -0.65 |
| Defensive | -0.97% | 4.10% | -0.24 |

The policy portfolio's small positive active return should be read as an historical allocation result, not evidence of persistent alpha. Lower-risk portfolios lagged the equity-heavier benchmark in return while reducing risk.

### Observed-history sensitivity

The all-observed sample begins 2023-04-18 and contains 798 observations. Policy returned 13.86% at 8.44% volatility; 60/40 returned 13.86% at 8.56%. The shorter period does not overturn the broad risk ranking, but it is not a substitute for the common-history primary comparison.

## 6. Risk summary

| Portfolio | Volatility | 1-day 95% VaR | 1-day 95% ES |
|---|---:|---:|---:|
| 60/40 | 8.50% | 0.85% | 1.10% |
| Policy | 8.27% | 0.86% | 1.16% |
| Risk parity | 6.13% | 0.66% | 0.91% |
| Minimum volatility | 4.96% | 0.57% | 0.71% |
| Defensive | 7.24% | 0.77% | 1.23% |

Volatility and contribution estimates use the trailing 504-observation sample, 25% diagonal covariance shrinkage, and 252-day annualization. VaR and ES are loss magnitudes from a 252-observation historical simulation.

## 7. Drawdown analysis

The core maximum drawdowns were 60/40 -21.23%, Policy -21.12%, Risk parity -16.78%, Minimum volatility -14.99%, Defensive -16.87%.

Drawdown mitigation was strongest in the minimum-volatility and risk-parity portfolios. Drawdowns are path-dependent historical outcomes; smaller past losses do not establish protection in a future regime.

## 8. VaR and expected shortfall

| Portfolio | Forecasts | Breaches | Rate | Kupiec p | Coverage |
|---|---:|---:|---:|---:|---|
| 60/40 | 2,341 | 139 | 5.94% | 0.043 | Rejected at 5% |
| Policy | 2,341 | 133 | 5.68% | 0.138 | Not rejected at 5% |
| Risk parity | 2,341 | 127 | 5.43% | 0.352 | Not rejected at 5% |
| Minimum volatility | 2,341 | 137 | 5.85% | 0.065 | Not rejected at 5% |
| Defensive | 2,341 | 129 | 5.51% | 0.265 | Not rejected at 5% |

At a 5% test size, the 60/40 benchmark rejects unconditional coverage; the other four portfolios do not. This is adverse model evidence that should remain visible: historical simulation is backward-looking, overlapping regimes affect the test, and a non-rejection is not proof that tail risk is correctly specified.

## 9. Risk contribution

| Portfolio | Largest contributor | Contribution share |
|---|---|---:|
| 60/40 | VTI (U.S. Equity) | 45.55% |
| Policy | VTI (U.S. Equity) | 35.50% |
| Risk parity | XRE.TO (Real Estate) | 14.29% |
| Minimum volatility | XIC.TO (Canadian Equity) | 28.98% |
| Defensive | CGL.TO (Gold) | 33.28% |

Capital diversification is not the same as risk diversification. US equities dominate 60/40 and policy portfolio volatility, while gold is the largest contributor in the defensive portfolio. Risk-parity contributions are the most even by design.

## 10. Stress-test results

| Scenario | Type | 60/40 | Policy | Risk parity | Minimum volatility | Defensive |
|---|---|---:|---:|---:|---:|---:|
| COVID-19 sell-off | Historical | -19.69% | -20.10% | -13.31% | -11.09% | -14.40% |
| 2022 inflation and rate shock | Historical | -11.45% | -10.56% | -10.33% | -9.07% | -8.70% |
| Equity bear market | Hypothetical | -15.00% | -14.45% | -8.16% | -6.92% | -8.90% |
| Recession | Hypothetical | -9.70% | -10.15% | -4.14% | -2.46% | -5.10% |
| Inflation and rate shock | Hypothetical | -11.65% | -10.60% | -10.48% | -9.65% | -7.95% |
| Global risk-off | Hypothetical | -9.05% | -9.05% | -3.65% | -2.71% | -4.21% |
| CAD depreciation | Hypothetical | 3.70% | 3.70% | 2.98% | 1.28% | 3.71% |

The defensive portfolio loses less than 60/40 in all six adverse loss scenarios and is strongest in the inflation/rate configurations. Minimum volatility has the smallest loss in the equity-bear, recession, global-risk-off, and COVID configurations. CAD depreciation is positive because unhedged foreign assets translate upward in CAD. Historical scenarios use observed portfolio windows with modeled components; hypothetical rows are fixed assumptions.

## 11. Rebalancing recommendation

Status is **PROPOSED**, not executed. The 60/40 monitor recommends **Rebalance To Target** under `drift_bands_v1` because ZAG.TO is outside its band. Full reset requires 4.24% turnover, costs an estimated 0.42 bps of NAV, and reduces model-estimated volatility from 8.94% to 8.50%. The volatility change is a model estimate, not a realized benefit.

| Asset | Current | Target | Band | Trade | Action |
|---|---:|---:|---:|---:|---|
| BND | 9.26% | 10.00% | 8.50%–11.50% | 0.74% | BUY |
| VTI | 26.23% | 25.00% | 22.00%–28.00% | -1.23% | SELL |
| XEF.TO | 15.35% | 15.00% | 12.00%–18.00% | -0.35% | SELL |
| XIC.TO | 22.66% | 20.00% | 17.00%–23.00% | -2.66% | SELL |
| ZAG.TO | 26.50% | 30.00% | 27.00%–33.00% | 3.50% | BUY |

## 12. Key risks to monitor

- Equity concentration remains the dominant risk driver in 60/40 and policy.
- Inflation/rate shocks can make nominal bonds and equities fall together.
- Unhedged foreign holdings create material CAD translation sensitivity.
- Optimized weights are sensitive to covariance estimation and constraints.
- Gold, REIT, and cash proxy behavior can diverge from the calibration window.
- The 60/40 VaR coverage rejection warrants model monitoring and challenger tests.

## 13. Limitations

- Performance is a constant-weight backcast with no trading costs or taxes.
- Optimized portfolios are in-sample and do not demonstrate out-of-sample alpha.
- The core sample excludes observations unavailable across the full universe; the all-observed sample is shorter and begins in 2023.
- Historical simulation VaR assumes the trailing window is informative.
- Hypothetical shocks are judgmental and omit second-order market dynamics.
- Rebalancing costs are estimates; no order was created or executed.
- Proxies and CAD translation conventions can differ from an institution's actual mandates, hedges, fees, liquidity, tax, and governance constraints.

## 14. Conclusion

The policy portfolio shows a modest historical improvement over 60/40 in the governed backcast, while risk parity, minimum volatility, and the defensive rule illustrate distinct ways to reduce total and drawdown risk. No single portfolio dominates every objective. The appropriate institutional choice depends on return requirements, drawdown tolerance, governance capacity, and confidence in estimation assumptions. The platform is decision support—not an investment recommendation or forecast.

### Methodology ledger

- Performance: `performance_daily_constant_weight_core_v1`
- VaR backtest: `var_backtest_historical_core_v1`
- Risk contribution: `risk_contribution_504d_diag25_v1`
- Stress: `stress_fixed_start_weight_v1`
- Rebalancing: `annual_drift_full_reset_v1`
