# Stress Testing and Rebalancing

## Stress-testing approach

The stress engine evaluates all five target portfolios under two historical proxy windows and five
hypothetical shocks. Each result is the arithmetic sum of starting weight multiplied by asset
holding-period impact. Contributions reconcile exactly to the portfolio result, but the
calculation does not represent constant-weight rebalancing through the scenario.

Historical windows cover the COVID-19 sell-off from 2020-02-19 through 2020-03-23 and the 2022
inflation/rate shock from 2021-12-31 through 2022-12-30. Pre-inception CBIL components are labeled
as modeled. Hypothetical scenarios are illustrative assumptions, not forecasts or probabilities.

| Scenario | 60/40 | Policy | Risk parity | Minimum volatility | Defensive |
|---|---:|---:|---:|---:|---:|
| COVID-19 historical | -19.69% | -20.10% | -13.37% | -11.11% | -14.40% |
| 2022 historical | -10.44% | -9.37% | -9.98% | -8.74% | -8.00% |
| Equity bear | -15.00% | -14.45% | -8.18% | -6.92% | -8.90% |
| Recession | -9.70% | -10.15% | -4.17% | -2.46% | -5.10% |
| Inflation/rates | -11.65% | -10.60% | -10.50% | -9.64% | -7.95% |
| Global risk-off | -9.05% | -9.05% | -3.67% | -2.70% | -4.21% |
| CAD depreciation | 3.70% | 3.70% | 2.96% | 1.25% | 3.71% |

The defensive portfolio loses less than 60/40 in the six adverse scenarios, while minimum
volatility has the smallest loss in four. The results depend on fixed starting weights, proxy
behavior, and assumed shocks and do not establish future protection.

## Rebalancing rule

The rebalancing pipeline creates proposed monitoring trades; it does not use live holdings or
execute orders. It treats each eligible target as fully reset immediately before the first of the
latest 252 Canadian valuation intervals, then compounds those intervals without interim
rebalancing. The original target-definition date, assumed reset date, first return endpoint, and
interval count are stored separately. When fewer than 252 post-effective intervals exist, the
target-definition date is the assumed reset. A target is not monitored until at least one
post-effective return exists.

Bands are symmetric around non-zero targets:

| Sleeve | Half-width |
|---|---|
| Public equity | 20% of target, 1.5-point floor, 3-point cap |
| Fixed income | 15% of target, 1.5-point floor, 3-point cap |
| Gold and real estate | 20% of target, 1-point floor, 2-point cap |
| Cash | 1 percentage point |

A boundary value remains inside the band. If any sleeve breaches, all eligible sleeves reset to
target; otherwise every proposed trade is zero. Turnover is half the sum of absolute trade
weights. Estimated cost is absolute trade weight multiplied by sleeve cost in basis points and is
reported as a fraction of NAV.

For 2026-07-17, only the benchmark and policy definitions have history after their effective
dates. ZAG in the 60/40 benchmark drifts to 26.52%, below its 27% lower band. The proposed full
reset has 4.42% turnover, an estimated cost of 0.0045% of NAV (0.45 basis points), and modeled
volatility of 9.03% before versus 8.57% after. Policy remains within its bands. Risk parity,
minimum volatility, and defensive targets are dated 2026-07-17 and are correctly omitted until
post-effective returns exist.

## Limitations

Stress tests omit rebalancing, liquidity, tax, and market-impact effects. Rebalancing estimates
omit contributions and withdrawals, settlement, tax lots, minimum trade sizes, changing spreads,
and account-size effects. Transaction-cost inputs and covariance-based volatility estimates are
illustrative, not executable quotes or forecasts.
