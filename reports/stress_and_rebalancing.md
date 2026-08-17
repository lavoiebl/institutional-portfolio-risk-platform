# Stress Testing and Rebalancing

## Stress-testing approach

The stress engine evaluates all five target portfolios under two historical proxy windows and five
hypothetical shocks. Each result is the arithmetic sum of starting weight multiplied by asset
holding-period impact. Contributions therefore reconcile exactly to the portfolio result, but the
calculation does not represent daily constant-weight rebalancing.

Historical windows cover the COVID-19 sell-off from 2020-02-19 through 2020-03-23 and the 2022
inflation/rate shock from 2021-12-31 through 2022-12-30. Pre-inception CBIL components are explicitly
labeled as modeled. The hypothetical scenarios are illustrative assumptions rather than forecasts
or probability statements.

| Scenario | 60/40 | Policy | Risk parity | Minimum volatility | Defensive |
|---|---:|---:|---:|---:|---:|
| COVID-19 historical | -19.69% | -20.10% | -13.31% | -11.09% | -14.40% |
| 2022 historical | -11.45% | -10.56% | -10.33% | -9.07% | -8.70% |
| Equity bear | -15.00% | -14.45% | -8.16% | -6.92% | -8.90% |
| Recession | -9.70% | -10.15% | -4.14% | -2.46% | -5.10% |
| Inflation/rates | -11.65% | -10.60% | -10.48% | -9.65% | -7.95% |
| Global risk-off | -9.05% | -9.05% | -3.65% | -2.71% | -4.21% |
| CAD depreciation | 3.70% | 3.70% | 2.98% | 1.28% | 3.71% |

The defensive portfolio loses less than 60/40 in the six adverse scenarios, while minimum
volatility has the smallest loss in four of them. These results are sensitive to fixed weights,
historical proxies, and assumed shocks and do not establish future protection.

## Rebalancing rule

The rebalancing pipeline creates proposed monitoring trades; it does not use live holdings or
execute orders. Current weights begin at target and drift over the latest 252 common daily returns
without interim rebalancing.

Bands are symmetric around non-zero targets:

| Sleeve | Half-width |
|---|---|
| Public equity | 20% of target, 1.5-point floor, 3-point cap |
| Fixed income | 15% of target, 1.5-point floor, 3-point cap |
| Gold and real estate | 20% of target, 1-point floor, 2-point cap |
| Cash | 1 percentage point |

A boundary value remains inside the band. If any sleeve breaches, all eligible sleeves reset to
target; otherwise every proposed trade is zero. Turnover is half the sum of absolute trade weights.
Estimated cost equals absolute trade weight multiplied by its sleeve cost in basis points and is
reported as a fraction of NAV.

For 2026-07-17, ZAG in the diversified 60/40 portfolio falls to 26.50%, below its 27% lower band.
The proposed reset has 4.24% turnover, estimated cost of 0.0042% of NAV, and modeled volatility of
8.94% before versus 8.50% after. The other four portfolios remain within their bands.

## Limitations

Stress tests omit rebalancing, liquidity, tax, and market-impact effects. Rebalancing estimates
omit contributions and withdrawals, settlement, tax lots, minimum trade sizes, changing spreads,
and account-size effects. Transaction-cost inputs and covariance-based volatility estimates are
illustrative, not executable quotes or forecasts.
