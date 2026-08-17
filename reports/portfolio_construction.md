# Portfolio Construction

## Portfolio set

All portfolios are long-only, fully invested, reported in CAD, and stored with versioned weights.
They are analytical allocations rather than investment recommendations.

| Proxy | Policy | 60/40 | Risk parity | Minimum volatility | Defensive |
|---|---:|---:|---:|---:|---:|
| XIC | 20.00% | 20.00% | 9.29% | 14.58% | 12.00% |
| VTI | 20.00% | 25.00% | 7.73% | 5.00% | 13.00% |
| XEF | 15.00% | 15.00% | 8.50% | 5.42% | 10.00% |
| ZAG | 20.00% | 30.00% | 32.46% | 40.00% | 25.00% |
| BND | 10.00% | 10.00% | 23.58% | 20.00% | 10.00% |
| CGL | 5.00% | 0.00% | 7.50% | 0.91% | 15.00% |
| XRE | 5.00% | 0.00% | 10.77% | 4.09% | 5.00% |
| CBIL | 5.00% | 0.00% | 0.17% | 10.00% | 10.00% |

The policy portfolio is a strategic diversified allocation. The 60/40 portfolio is the primary
benchmark. The defensive portfolio applies a fixed sleeve rule of 35% equity, 35% bonds, 20% real
diversifiers, and 10% cash.

## Optimization

Risk parity and minimum volatility use a covariance matrix estimated from the latest 504 complete
daily CAD observations with 25% diagonal shrinkage and 252-day annualization. The selected case is
the midpoint of a pre-specified sensitivity grid rather than the case with the lowest fitted
volatility.

| Input | Values tested |
|---|---|
| Lookback | 252, 504, and 756 observations |
| Diagonal shrinkage | 0%, 25%, and 50% |

Minimum volatility minimizes annualized portfolio variance. Risk parity minimizes deviations from
equal variance contributions across the seven risky assets; CBIL receives a zero risk budget but
remains eligible as a liquidity residual.

Optimizer bounds are:

| Proxy | Minimum | Maximum |
|---|---:|---:|
| XIC | 5% | 30% |
| VTI | 5% | 35% |
| XEF | 5% | 25% |
| ZAG | 5% | 40% |
| BND | 0% | 30% |
| CGL | 0% | 15% |
| XRE | 0% | 15% |
| CBIL | 0% | 10% |

Group limits allow 25–65% public equity, 20–60% bonds, 5–25% real diversifiers, 0–10% cash, and
no more than 45% in the explicitly USD-traded VTI and BND positions.

Every solution must converge, satisfy all bounds, reconcile weights to one, and reconcile asset
volatility contributions to portfolio volatility. Results record estimation dates, concentration,
binding constraints, objective value, and covariance assumptions.

## Interpretation

Strategic and defensive histories are hypothetical constant-weight backcasts. Optimized weights
were estimated using the same historical sample in which they are evaluated, so their results are
in-sample diagnostics rather than out-of-sample evidence. Minimum volatility is visibly
constraint-dependent, and no allocation is presented as a forecast.

Stored weights are rounded to one basis point and must still sum exactly to one. Validation never
silently normalizes an invalid allocation.
