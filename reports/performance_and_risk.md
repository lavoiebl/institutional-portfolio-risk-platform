# Performance and Risk Methodology

## Return conventions

Daily portfolio return is the weighted sum of same-date asset returns under a
`DAILY_CONSTANT_WEIGHT` assumption. This isolates allocation effects and does not represent actual
trading or band rebalancing. The Bank of Canada three-month Treasury-bill series supplies the CAD
risk-free rate, using only yields available before each return interval.

Total and annualized returns are geometric. Volatility, downside deviation, tracking error, and
ratios use sample dispersion with 252 trading days for annualization. Undefined ratios are omitted
rather than stored as zero.

The output includes total and annualized return, volatility, excess return, Sharpe and Sortino
ratios, downside deviation, benchmark return, active return, tracking error, information ratio,
and beta.

## Drawdowns and rolling risk

The wealth index is the cumulative product of one plus each daily return. Drawdown equals wealth
divided by its running peak minus one. The model stores peak and recovery dates; a missing recovery
means the previous peak was not regained by the sample end.

Rolling volatility, downside deviation, tracking error, and beta use 63- and 252-observation
windows. Beta is portfolio/benchmark covariance divided by benchmark variance and is omitted when
that variance is effectively zero.

## VaR and expected shortfall

The baseline model is 95% one-day historical simulation using exactly the previous 252 portfolio
returns. The forecast-date return is excluded from estimation. VaR is stored as a positive loss
magnitude based on the interpolated fifth-percentile return. Expected shortfall is the positive
average loss at or below that threshold.

Backtesting matches each stored forecast to the same-date hypothetical portfolio return. A breach
occurs only when return is strictly below negative VaR. The Kupiec unconditional-coverage test
compares observed and expected breach frequencies at a 5% test size; it does not test breach
independence, and non-rejection is not model approval.

## Risk contribution

Volatility contribution uses the same 504-observation, 25%-shrinkage covariance estimate as the
selected optimized portfolios. Component contribution equals weight multiplied by marginal
volatility contribution. Components must sum to portfolio volatility and percentage contributions
must sum to one. Negative contributions are retained when present.

## Selected historical results

| Portfolio | Annualized return | Volatility | Sharpe | Maximum drawdown |
|---|---:|---:|---:|---:|
| Diversified 60/40 | 8.15% | 10.21% | 0.63 | -21.23% |
| Policy | 8.30% | 9.77% | 0.67 | -21.12% |
| Risk parity | 5.93% | 7.50% | 0.55 | -16.78% |
| Minimum volatility | 4.94% | 6.43% | 0.48 | -14.99% |
| Defensive | 7.35% | 7.73% | 0.71 | -16.87% |

In the core VaR backtest, the diversified 60/40 portfolio records 139 breaches against 117.1
expected and rejects unconditional 5% coverage (`p = 0.0429`). The other four portfolios do not
reject at that threshold. These are historical model diagnostics, not forecasts or loss bounds.

All result tables retain reporting currency, sample, portfolio result type, weight date,
annualization convention, and methodology version. SQL checks reconcile benchmark-relative
returns, risk totals, VaR breaches, and coverage summaries.
