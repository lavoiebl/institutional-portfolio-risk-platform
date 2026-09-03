# Institutional Multi-Asset Portfolio Review

**As of:** 2026-07-17 | **Reporting currency:** CAD | **Primary benchmark:** Diversified 60/40 Benchmark | **Annualization:** 252 Canadian valuation intervals

> Results are historical backcasts or model estimates, not forecasts. Optimized portfolios are
> in-sample. Stress tests are observed historical windows or explicitly hypothetical shocks. The
> rebalancing result is a proposed, unexecuted monitoring recommendation.

## 1. Executive summary

The core sample runs from 2016-01-06 through 2026-07-17 (2,644 Canadian valuation intervals).
Policy produced an 8.92% annualized return at 9.73% volatility versus 8.73% and 10.17% for 60/40.
Its Sharpe ratio was 0.73 versus 0.69.

Defensive had the highest core Sharpe ratio (0.77); minimum volatility had the lowest volatility
(6.40%). These comparisons are descriptive, and the optimized portfolios benefit from in-sample
estimation.

Policy's latest one-interval 95% historical VaR was 0.86% and expected shortfall was 1.16%. The
proposed 60/40 rebalance is triggered by ZAG.TO at 26.52%, below its 27.00% lower band; full reset
implies 4.42% one-way turnover and 0.45 basis points of NAV in estimated transaction cost.

## 2. Portfolio universe

| Portfolio | Construction | Evidence label | Weight date |
|---|---|---|---|
| Diversified 60/40 Benchmark | Static 60/40 | Hypothetical static backcast | 2016-01-01 |
| Institutional Policy Portfolio | Static diversified policy | Hypothetical static backcast | 2016-01-01 |
| Constrained Risk-Parity Portfolio | Constrained equal risk contribution | In-sample optimized backcast | 2026-07-17 |
| Constrained Minimum-Volatility Portfolio | Constrained minimum volatility | In-sample optimized backcast | 2026-07-17 |
| Defensive Stress-Resilient Portfolio | Fixed defensive sleeve rule | Hypothetical rules-based backcast | 2026-07-17 |

The eight-asset universe spans Canadian, U.S., and international equities; Canadian and U.S.
bonds; gold; Canadian REITs; and Canadian T-bills. All weights are long-only and sum to 100%.

## 3. Portfolio comparison

| Portfolio | Ann. return | Ann. vol. | Sharpe | Max drawdown |
|---|---:|---:|---:|---:|
| 60/40 | 8.73% | 10.17% | 0.69 | -21.23% |
| Policy | 8.92% | 9.73% | 0.73 | -21.12% |
| Risk parity | 6.20% | 7.47% | 0.59 | -16.84% |
| Minimum volatility | 5.11% | 6.40% | 0.51 | -15.01% |
| Defensive | 7.80% | 7.70% | 0.77 | -16.87% |

Policy modestly improved both return and volatility versus 60/40. Risk parity and minimum
volatility traded return for lower realized risk, while the defensive rule delivered the
strongest risk-adjusted outcome in this sample.

## 4. Benchmark-relative performance

| Portfolio | Active return | Tracking error | Information ratio |
|---|---:|---:|---:|
| Policy | 0.13% | 1.26% | 0.10 |
| Risk parity | -2.59% | 4.60% | -0.56 |
| Minimum volatility | -3.70% | 5.12% | -0.72 |
| Defensive | -1.07% | 4.08% | -0.26 |

The policy result is a historical allocation outcome, not evidence of persistent alpha.

### Observed-history sensitivity

The all-observed sample contains 817 intervals from 2023-04-18 through 2026-07-17. Policy returned
14.24% at 8.41% volatility; 60/40 returned 14.10% at 8.53%. The shorter period does not replace
the common-history primary comparison.

## 5. Risk summary

| Portfolio | 504-interval volatility | Latest 95% VaR | Latest 95% ES |
|---|---:|---:|---:|
| 60/40 | 8.57% | 0.85% | 1.11% |
| Policy | 8.32% | 0.86% | 1.16% |
| Risk parity | 6.16% | 0.66% | 0.92% |
| Minimum volatility | 4.97% | 0.57% | 0.71% |
| Defensive | 7.28% | 0.77% | 1.23% |

Volatility and contribution estimates use 504 intervals, 25% diagonal covariance shrinkage, and
252-interval annualization. VaR and ES are positive loss magnitudes estimated from the preceding
252 observations.

## 6. VaR backtest

| Portfolio | Forecasts | Breaches | Rate | Kupiec p | Coverage |
|---|---:|---:|---:|---:|---|
| 60/40 | 2,392 | 141 | 5.89% | 0.051 | Not rejected at 5% |
| Policy | 2,392 | 136 | 5.69% | 0.132 | Not rejected at 5% |
| Risk parity | 2,392 | 130 | 5.43% | 0.336 | Not rejected at 5% |
| Minimum volatility | 2,392 | 137 | 5.73% | 0.110 | Not rejected at 5% |
| Defensive | 2,392 | 131 | 5.48% | 0.292 | Not rejected at 5% |

The 60/40 result is very close to the 5% rejection threshold and merits monitoring. A
non-rejection is not proof that tail risk is correctly specified, and the Kupiec test does not
test breach clustering.

## 7. Risk contribution

| Portfolio | Largest contributor | Contribution share |
|---|---|---:|
| 60/40 | VTI (U.S. Equity) | 45.85% |
| Policy | VTI (U.S. Equity) | 35.86% |
| Risk parity | XIC.TO (Canadian Equity) | 14.29% |
| Minimum volatility | XIC.TO (Canadian Equity) | 29.22% |
| Defensive | CGL.TO (Gold) | 33.16% |

Capital diversification is not the same as risk diversification. U.S. equities dominate 60/40
and policy volatility; risk-parity contributions are the most even by design.

## 8. Stress-test results

| Scenario | Type | 60/40 | Policy | Risk parity | Minimum volatility | Defensive |
|---|---|---:|---:|---:|---:|---:|
| COVID-19 sell-off | Historical | -19.69% | -20.10% | -13.37% | -11.11% | -14.40% |
| 2022 inflation and rate shock | Historical | -10.44% | -9.37% | -9.98% | -8.74% | -8.00% |
| Equity bear market | Hypothetical | -15.00% | -14.45% | -8.18% | -6.92% | -8.90% |
| Recession | Hypothetical | -9.70% | -10.15% | -4.17% | -2.46% | -5.10% |
| Inflation and rate shock | Hypothetical | -11.65% | -10.60% | -10.50% | -9.64% | -7.95% |
| Global risk-off | Hypothetical | -9.05% | -9.05% | -3.67% | -2.70% | -4.21% |
| CAD depreciation | Hypothetical | 3.70% | 3.70% | 2.96% | 1.25% | 3.71% |

Historical scenarios use observed proxy windows with explicitly modeled pre-CBIL cash where
needed; hypothetical rows are fixed assumptions.

## 9. Rebalancing recommendation

Status is **PROPOSED**, not executed. Only the benchmark and policy definitions have post-effective
history as of 2026-07-17. The 60/40 monitor recommends **Rebalance To Target** under
`drift_bands_v1` because ZAG.TO is outside its band. Full reset requires 4.42% turnover, costs an
estimated 0.45 basis points of NAV, and reduces model-estimated volatility from 9.03% to 8.57%.
The snapshot assumes a full reset immediately before its latest 252 return intervals; this
monitoring reset assumption is stored separately from the 2016 target-definition date.

| Asset | Current | Target | Band | Trade | Action |
|---|---:|---:|---:|---:|---|
| BND | 9.06% | 10.00% | 8.50%–11.50% | 0.94% | BUY |
| VTI | 26.26% | 25.00% | 22.00%–28.00% | -1.26% | SELL |
| XEF.TO | 15.59% | 15.00% | 12.00%–18.00% | -0.59% | SELL |
| XIC.TO | 22.57% | 20.00% | 17.00%–23.00% | -2.57% | SELL |
| ZAG.TO | 26.52% | 30.00% | 27.00%–33.00% | 3.48% | BUY |

Policy remains within its bands. The three targets dated 2026-07-17 are omitted until a
post-effective return exists rather than being retrospectively drifted.

## 10. Limitations

- Performance is a constant-weight backcast with no trading costs or taxes.
- Optimized portfolios are in-sample and do not demonstrate out-of-sample alpha.
- A Canadian valuation calendar preserves endpoint wealth but compresses paths occurring entirely
  while Canada is closed.
- Historical simulation VaR assumes the trailing window is informative.
- Hypothetical shocks are judgmental and omit second-order market dynamics.
- Rebalancing costs are estimates; no order was created or executed.
- ETF proxies and CAD translation can differ from an investor's mandates, hedges, fees, liquidity,
  tax, and governance constraints.

## 11. Conclusion

Policy shows a modest historical improvement over 60/40 in the governed backcast, while risk
parity, minimum volatility, and the defensive rule illustrate different ways to reduce total and
drawdown risk. No single portfolio dominates every objective. The platform is decision support,
not an investment recommendation or forecast.

### Methodology ledger

- Asset returns: `total_return_cad_canadian_calendar_v2`
- Performance: `performance_daily_constant_weight_core_v2`
- Optimization: `portfolio_optimization_504d_diag25_v2`
- VaR backtest: `var_backtest_historical_core_v1`
- Risk contribution: `risk_contribution_504d_diag25_v1`
- Stress: `stress_fixed_start_weight_v1`
- Rebalancing: `annual_drift_full_reset_v3`
- Power BI export: `powerbi_export_v2`
