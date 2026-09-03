# Performance and Risk Methodology

## Return conventions

Portfolio return is the weighted sum of same-interval asset returns under a
`DAILY_CONSTANT_WEIGHT` assumption. The field name is retained for schema compatibility, but an
observation is one Canadian valuation interval and may span multiple calendar days. This isolates
allocation effects and does not represent actual trading or band rebalancing.

Total and annualized returns are geometric. Volatility, downside deviation, tracking error, and
ratios use sample dispersion with 252 intervals for annualization. The Bank of Canada
three-month Treasury-bill series supplies the CAD risk-free rate using only yields available
before each interval. Undefined ratios are omitted rather than stored as zero.

## Drawdowns and rolling risk

The wealth index is the cumulative product of one plus each return. Drawdown equals wealth divided
by its running peak minus one. The model stores peak and recovery dates; a missing recovery means
the previous peak was not regained by the sample end.

Rolling volatility, downside deviation, tracking error, and beta use 63- and 252-observation
windows. Beta is portfolio/benchmark covariance divided by benchmark variance and is omitted when
that variance is effectively zero.

## VaR and expected shortfall

The baseline model is 95% one-interval historical simulation using exactly the previous 252
portfolio returns. The forecast-date return is excluded. VaR is a positive loss magnitude based
on the interpolated fifth-percentile return; expected shortfall is the positive average loss at or
below that threshold.

Backtesting matches each forecast to the same-date hypothetical return. A breach occurs only when
return is strictly below negative VaR. The Kupiec unconditional-coverage test compares observed
and expected breach frequencies at a 5% test size. It does not test breach independence, and
non-rejection is not model approval.

## Risk contribution

Volatility contribution uses the same 504-observation, 25%-shrinkage covariance estimate as the
selected optimized portfolios. Component contributions reconcile to portfolio volatility and
percentage contributions reconcile to one. Negative contributions are retained when present.

## Selected core results

| Portfolio | Annualized return | Volatility | Sharpe | Maximum drawdown |
|---|---:|---:|---:|---:|
| Diversified 60/40 | 8.73% | 10.17% | 0.69 | -21.23% |
| Policy | 8.92% | 9.73% | 0.73 | -21.12% |
| Risk parity | 6.20% | 7.47% | 0.59 | -16.84% |
| Minimum volatility | 5.11% | 6.40% | 0.51 | -15.01% |
| Defensive | 7.80% | 7.70% | 0.77 | -16.87% |

The core VaR backtest contains 2,392 forecasts per portfolio and 119.6 expected breaches. Observed
breaches are 141 for 60/40, 136 for policy, 130 for risk parity, 137 for minimum volatility, and
131 for defensive. None rejects unconditional coverage at 5%; the 60/40 result is borderline
(`p = 0.0506`). These are historical model diagnostics, not forecasts or loss bounds.

All result tables retain reporting currency, sample, result type, weight date, annualization
convention, and complete return/performance methodology lineage. SQL checks reconcile
benchmark-relative returns, risk totals, VaR breaches, and coverage summaries.
