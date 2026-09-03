# Data Dictionary

This document summarizes the governed contracts implemented in `sql/01_schema.sql`. Unless noted,
returns, weights, rates, shocks, and contributions are decimal fractions; dates are ISO dates;
timestamps are UTC; and methodology identifiers are stable strings supplied by the pipeline.

## Core entities

| Table | Grain | Purpose and governed fields |
|---|---|---|
| `asset_classes` | One sleeve | Controlled asset-class taxonomy. |
| `assets` | One proxy | Ticker, sleeve, trading currency, provider identifier, and active flag. |
| `prices` | Asset × provider trading date | Positive adjusted close, optional raw close, currency, and source run. |
| `asset_valuations` | Asset × Canadian valuation date × methodology | Causally aligned local adjusted level, source price date/age, optional USD/CAD date/age/level, CAD value, calendar, and source run. |
| `daily_returns` | Asset × Canadian valuation interval end × methodology | CAD total return, source label, modeled flag, and source run. The field name remains for schema compatibility even when an interval spans several calendar days. |
| `reference_rates` | Series × publication date | Annualized decimal rate, provider, unit, and source run. |
| `portfolios` | One versioned portfolio | Name, construction method, benchmark, currency, methodology, and active flag. |
| `portfolio_weights` | Portfolio × effective date × asset × weight type × methodology | Immutable long-only weights that must sum to one without silent normalization. |
| `benchmark_weights` | Benchmark × effective date × asset × methodology | Benchmark composition reconciled exactly to canonical benchmark target rows. |
| `portfolio_returns` | Portfolio × interval end × performance methodology | Portfolio, benchmark, and active return plus sample, result type, weight date, rebalancing assumption, currency, and source-return methodology. |
| `performance_metrics` | Portfolio × as-of date × sample × metric × performance methodology | Metric value/unit, sample dates/count, 252-interval annualization, risk-free lineage, result labels, and source-return methodology. |
| `rolling_metrics` | Portfolio × metric date × window × metric × methodology | Rolling risk values with full performance lineage. |
| `drawdowns` | Portfolio × interval end × methodology | Wealth, running peak, drawdown, peak/recovery dates, and performance lineage. |
| `var_results` | Portfolio × forecast date × model × confidence × horizon × methodology | Positive-loss VaR/ES forecast from prior observations, sample, and performance lineage. |
| `var_backtests` | Portfolio × forecast date × model × confidence × horizon × methodology | Forecast, matched return/loss, strict breach flag, and forecast/performance lineage. |
| `var_backtest_summaries` | Portfolio × final forecast × model × confidence × horizon × sample × methodology | Expected/observed breaches, Kupiec statistic/p-value/status, loss summaries, period, and lineage. |
| `risk_contributions` | Portfolio × as-of date × asset × methodology | Weight, marginal/component/percentage volatility contribution, portfolio volatility, covariance inputs, sample, and lineage. |
| `stress_scenarios` | One scenario | Historical or hypothetical definition, dates, currency, description, and methodology. |
| `stress_assumptions` | Scenario × asset class × methodology | Versioned illustrative sleeve shocks. |
| `stress_results` | Scenario × portfolio × asset × methodology | Starting weight, asset impact, contribution, repeated portfolio total, impact type, sample, and lineage. |
| `rebalance_rules` | Portfolio × rule version × asset | Target, sleeve-sensitive lower/upper bands, and illustrative one-way cost. |
| `rebalance_runs` | One governed monitoring run | Proposed status, target-definition date, assumed reset date, source interval, recommendation, breach count, turnover, cost, and pre/post risk. |
| `rebalance_trades` | Run × asset | Current/target/band/post-trade weights, breach, self-financing trade, action, and cost. |
| `powerbi_export_log` | Export run × dataset | Counts, status, portable path, source relation, SHA-256, as-of date, and export methodology. |

Foreign keys prevent analytical facts from referring to missing assets, sleeves, portfolios,
scenarios, or rebalance runs. Controlled-value and numerical checks reject invalid currencies,
bounds, dates, price signs, loss signs, and workflow statuses.

## Reporting views

| View | Reporting contract |
|---|---|
| `vw_portfolio_weights` | Asset-level weights with portfolio, ticker, sleeve, currency, type, and methodology. |
| `vw_asset_class_exposures` | Weights aggregated by sleeve. |
| `vw_monthly_returns` | Geometrically compounded portfolio and benchmark returns by month with source-return lineage. |
| `vw_portfolio_vs_benchmark` | Interval portfolio, benchmark, and active returns with complete lineage. |
| `vw_performance_metrics` | Performance summaries with portfolio/benchmark identity, sample, currency, units, and lineage. |
| `vw_drawdowns` | Governed drawdown paths with peak and recovery dates. |
| `vw_rolling_risk` | 63/252-observation volatility, downside deviation, tracking error, and beta. |
| `vw_var_estimates` | Historical VaR and expected-shortfall forecasts. |
| `vw_var_breaches` | Forecasts, realized returns, losses, and breach flags. |
| `vw_var_backtest_summary` | Expected/observed coverage, Kupiec diagnostics, period, and lineage. |
| `vw_risk_contributions` | Asset-level volatility contributions with covariance and source lineage. |
| `vw_risk_contribution_by_asset_class` | Contribution totals by sleeve. |
| `vw_stress_test_results` | Scenario impacts and contributions with portfolio/asset labels and lineage. |
| `vw_rebalance_runs` | Monitoring recommendation, target/reset/interval lineage, turnover, cost, and risk. |
| `vw_rebalance_trades` | Current, target, band, post-trade, breach, and trade details. |
| `vw_data_quality_checks` | Executable exception report across data, finance, lineage, and temporal controls. |

## Metric conventions

- **Annualized return:** geometric annualization from Canadian valuation-interval returns.
- **Annualized volatility:** sample standard deviation × √252.
- **Sharpe ratio:** annualized excess return divided by annualized volatility; the risk-free
  source and frequency are stored.
- **Sortino ratio:** annualized excess return divided by zero-target downside deviation.
- **Tracking error:** annualized sample standard deviation of portfolio minus benchmark returns.
- **Information ratio:** annualized active return divided by tracking error.
- **Drawdown:** wealth divided by its running peak minus one; recovery is the first later date on
  which wealth regains that peak.
- **Historical VaR:** positive loss at the linear fifth-percentile quantile of exactly the prior
  252 observations; the forecast-date return is excluded.
- **Expected shortfall:** positive average loss at or beyond the VaR threshold and never below VaR.
- **Rolling risk:** 63- and 252-observation trailing windows include the current observation because
  they are monitoring measures rather than forecasts.
- **VaR breach:** realized return strictly below negative VaR.
- **Kupiec coverage:** `REJECTED_5_PERCENT` means p-value below 0.05; non-rejection is not model
  acceptance and does not test independence.
- **Risk contribution:** marginal contribution is `(covariance × weights) / portfolio volatility`;
  component contribution is weight × marginal contribution; percentage contribution is component
  divided by portfolio volatility.
- **Historical stress:** starting weight × asset holding-period return, with no interim rebalance.
- **Hypothetical stress:** starting weight × versioned illustrative asset-class shock.
- **Turnover:** one-half of the sum of absolute proposed trade weights.
- **Rebalancing snapshot:** an eligible target compounded through at most the latest 252 Canadian
  valuation intervals. When more history exists, the calculation assumes a full reset immediately
  before the first included interval; `weight_as_of_date` remains the target-definition date and
  `assumed_reset_date` records the distinct monitoring assumption.
- **Estimated transaction cost:** sum of absolute trade weight × one-way cost bps / 10,000.

## Ingestion and sample contracts

- XIC observed dates define the Canadian valuation calendar and are cross-checked against other
  Canadian-listed proxies.
- Adjusted price and USD/CAD levels are aligned backward-only before returns are calculated.
  Foreign price and FX carries each have a seven-calendar-day maximum; Canadian prices must be
  same-date.
- `asset_valuations` persists source dates, ages, aligned levels, and calendar identity.
- Executable controls reconcile valuation currency and local levels to source prices, recompute CAD
  values, recompute observed returns from consecutive CAD valuations, and recompute modeled cash
  from the governed prior yield and elapsed days.
- Pre-CBIL cash uses Bank of Canada series `V80691344`, ACT/365, the actual interval-day count,
  and only yields published on or before the prior valuation date.
- `CORE` may include separately flagged modeled cash. `ALL_OBSERVED` begins at the first fully
  observed interval. Incomplete interior dates are errors in both samples.
- Existing identical rows make reruns idempotent; changed source values fail as revisions.
- Downloaded provider data and database files are excluded from version control.

## Optimization contracts

- The return matrix uses synchronized `total_return_cad_canadian_calendar_v2` intervals, ordered
  by date and requested asset order.
- Covariance output records window dates/count, shrinkage, and 252-interval annualization.
- Every optimization records method, ordered weights, volatility, risk contributions, objective,
  concentration, binding constraints, and covariance lineage.
- `RISK_PARITY_V2` and `MINIMUM_VOLATILITY_V2` use portfolio version `2.0`, the 2026-07-17
  as-of date, `portfolio_optimization_504d_diag25_v2`, and `optimized_bounds_v1`.
- The risk-parity method equalizes budgets across seven risky assets and applies the documented
  zero-budget finite-candidate tie-break for CBIL.
- `STRESS_RESILIENT_V1` remains a fixed `defensive_sleeve_rule_v1` design with 35% equity,
  35% bonds, 20% real diversifiers, and 10% cash.

## Power BI contracts

The exporter writes 17 business-key-sorted UTF-8 CSV datasets plus a deterministic manifest.
Every required dataset must be non-empty with exact columns, non-null unique keys, and matching
as-of dates. Any governed `ERROR` blocks the package. Checksums and portable paths are logged in
`powerbi_export_log`; provider-derived exports remain under ignored `data/powerbi_exports/`.
