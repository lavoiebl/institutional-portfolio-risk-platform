# Data Dictionary

This document defines the governed contracts implemented in `sql/01_schema.sql`. Unless otherwise stated, returns, weights, rates, shocks, and contributions are decimal fractions (for example, `0.05` means 5%); dates are ISO dates; timestamps are UTC; and monetary values state their currency. Identifiers and methodology versions are stable `VARCHAR` values supplied by the pipeline rather than database-generated row numbers.

## Core entities

| Table | Grain and primary key | Purpose and governed fields |
|---|---|---|
| `asset_classes` | One sleeve; `asset_class_id` | Controlled taxonomy with unique `name` and optional description. |
| `assets` | One proxy; `asset_id` | Ticker, name, sleeve, trading currency, provider, provider symbol, and active flag. `(provider, provider_symbol)` is unique. |
| `prices` | Asset × trading date; `(asset_id, price_date)` | Positive adjusted close, optional raw close, three-letter currency, and source run. |
| `daily_returns` | Asset × date × methodology; `(asset_id, return_date, methodology_version)` | Validated total return in CAD, reporting currency, `return_source`, `is_model_estimate`, and source run. Methodology `total_return_cad_v1` uses adjusted prices, unhedged USD/CAD conversion where needed, and a separately flagged pre-CBIL cash model. |
| `reference_rates` | Series × publication date; `(series_id, rate_date)` | Annualized decimal reference rate, unit, provider, and source run used by governed models. |
| `portfolios` | One portfolio definition; `portfolio_id` | Unique name/version, construction method, optional benchmark, base currency, methodology, and active flag. |
| `portfolio_weights` | Portfolio × effective date × asset × type × methodology | Long-only target or observed weight. Target definitions are immutable in Python, loaded transactionally, and validated to sum to one within 0.000001 without silent normalization. |
| `benchmark_weights` | Benchmark × effective date × asset × methodology | Long-only benchmark composition derived from the canonical benchmark target definition; totals and exact reconciliation to benchmark `TARGET` rows are executable quality checks. |
| `portfolio_returns` | Portfolio × date × methodology | Portfolio, optional benchmark, and optional active return with reporting currency, result type, weight as-of date, rebalancing assumption, sample mode, and methodology. Stored outputs are hypothetical constant-weight backcasts, not observed account returns. |
| `performance_metrics` | Portfolio × as-of date × sample × metric × methodology | Defined absolute and benchmark-relative metric values with unit, sample start/count, result type, weight date, rebalancing assumption, CAD currency, 252-day annualization, and risk-free-series lineage. Undefined ratios are omitted. |
| `risk_metrics` | Portfolio × as-of date × window × metric × methodology | Point-in-time metric value and unit for a positive lookback window. |
| `rolling_metrics` | Portfolio × metric date × window × metric × methodology | Trailing risk value and unit plus annualization, CAD currency, sample, result type, weight date, rebalancing assumption, and source-performance methodology. |
| `drawdowns` | Portfolio × date × methodology | Wealth index, running peak, non-positive drawdown, peak/recovery dates, and complete source-performance lineage. A null recovery means no recovery by the available sample end. |
| `var_results` | Portfolio × forecast date × model × confidence × horizon × methodology | Positive-loss VaR/ES estimates, lookback, currency, sample, and source-performance lineage; expected shortfall cannot be below VaR. |
| `var_backtests` | Portfolio × forecast date × model × confidence × horizon × methodology | Stored VaR/ES forecast, matched hypothetical realized return/loss, strict breach flag, currency, sample, and forecast/performance lineage. |
| `var_backtest_summaries` | Portfolio × final forecast date × model × confidence × horizon × sample × methodology | Expected/observed breaches and rates, Kupiec coverage statistic/p-value/status, average forecast losses, breach loss, maximum loss, period, and full lineage. |
| `risk_contributions` | Portfolio × as-of date × asset × methodology | Weight, marginal/component/percentage annualized-volatility contribution, total portfolio volatility, covariance lookback/shrinkage/window, currency, sample, and portfolio/return lineage. All governed assets are retained. |
| `stress_scenarios` | One scenario definition; `scenario_id` | Unique name/version, historical or hypothetical type, description, conditional close-to-close dates, CAD currency, fixed-start-weight calculation method, and methodology. |
| `stress_assumptions` | Scenario × asset class × methodology | Sleeve shock and documented assumption source. |
| `stress_results` | Scenario × portfolio × asset × methodology | Starting weight, asset impact, contribution, repeated portfolio total, observed/modeled/hypothetical impact type, CAD currency, sample, portfolio lineage, source methodology, and calculation method. |
| `rebalance_rules` | Portfolio × rule version × asset | Target within sleeve-sensitive lower/upper bands, illustrative one-way basis-point cost assumption, and methodology. |
| `rebalance_runs` | One governed run; `rebalance_run_id` | Portfolio/date/rule and `PROPOSED` workflow status; recommendation, 252-observation hypothetical-drift lineage, breach count, turnover, cost fraction of NAV, accepted covariance inputs, and pre/post annualized volatility. |
| `rebalance_trades` | Rebalance run × asset | Complete governed universe with current/target/band/post-trade weights, breach flag, self-financing proposed trade, action, cost bps, estimated cost fraction of NAV, CAD reporting perspective, and methodology. |
| `powerbi_export_log` | Export run × dataset | Export timestamp, row/column counts, quality status, portable output path, source relation, SHA-256 content checksum, analysis as-of date, and methodology lineage. Identical reruns insert zero; changed content under the same run fails as a revision. |

All governed tables include `created_at` where record-level audit timing is useful. Foreign keys prevent analytical facts from referring to missing assets, sleeves, portfolios, scenarios, or rebalance runs. Controlled-value and numerical checks reject invalid currencies, bounds, dates, price signs, loss signs, and workflow statuses at write time.

## Reporting views

The governed views are implemented in `sql/02_reporting_views.sql` and are created by the database builder.

| View | Reporting contract |
|---|---|
| `vw_portfolio_weights` | Asset-level weights enriched with portfolio, ticker, sleeve, currency, weight type, and methodology labels. |
| `vw_asset_class_exposures` | Weights aggregated to portfolio, effective date, sleeve, weight type, and methodology. |
| `vw_monthly_returns` | Geometrically compounded portfolio and benchmark returns by calendar month; benchmark return remains null if any daily benchmark observation is missing. |
| `vw_portfolio_vs_benchmark` | Daily portfolio, benchmark, and active returns with benchmark identity and reporting currency. |
| `vw_performance_metrics` | Performance summaries enriched with portfolio and benchmark identity plus sample, lineage, currency, unit, annualization, and risk-free labels. |
| `vw_risk_metrics` | Point-in-time risk metrics enriched with portfolio and base-currency labels. |
| `vw_drawdowns` | Governed drawdown paths with peak and recovery dates. |
| `vw_rolling_risk` | 63/252-observation rolling volatility, downside deviation, tracking error, and beta with full lineage. |
| `vw_var_estimates` | Historical VaR and expected-shortfall forecasts with confidence, horizon, lookback, and lineage. |
| `vw_var_breaches` | VaR forecasts, realized returns, and breach flags for model review. |
| `vw_var_backtest_summary` | Expected-versus-observed coverage, Kupiec diagnostics, loss severity, period, and lineage by portfolio/sample. |
| `vw_risk_contributions` | Asset-level weights and marginal/component/percentage volatility contributions with instrument, sleeve, estimator, and lineage labels. |
| `vw_risk_contribution_by_asset_class` | Weights and component/percentage risk contributions summed by sleeve with portfolio-volatility and lineage labels. |
| `vw_stress_test_results` | Scenario impacts and contributions enriched with scenario dates/type, portfolio, asset/sleeve, weight, impact lineage, currency, and methodology labels. |
| `vw_rebalance_runs` | Portfolio recommendation, drift lineage, breach count, turnover, cost fraction, and pre/post volatility with portfolio labels. |
| `vw_rebalance_trades` | Current/target/band/post-trade weights, breach and trade details enriched with run, portfolio, risk, and ticker labels. |
| `vw_data_quality_checks` | Executable exception report using the governed fields and severities below, including portfolio totals, benchmark totals, and canonical benchmark reconciliation. |

## Metric conventions

- **Annualized return:** geometrically annualized from periodic total returns.
- **Annualized volatility:** sample standard deviation of daily returns × √252.
- **Sharpe ratio:** annualized excess return divided by annualized volatility; risk-free source and frequency must be stored.
- **Sortino ratio:** annualized excess return divided by annualized downside deviation; target return must be explicit.
- **Tracking error:** annualized sample standard deviation of portfolio minus benchmark daily returns.
- **Information ratio:** annualized active return divided by tracking error.
- **Drawdown:** wealth index divided by the running peak minus one; recovery is the first later
  date wealth regains that row's peak. The first return date proxies for pre-sample initial capital
  when the first stored return is negative.
- **Historical VaR:** positive loss magnitude at the linear 5th-percentile quantile of exactly the
  prior 252 observations. The forecast-date return is excluded.
- **Expected shortfall:** positive average loss magnitude among prior returns at or below the VaR
  return threshold. Stored expected shortfall must be no less than VaR.
- **Rolling risk:** 63- and 252-observation trailing windows include the metric-date return because
  they are monitoring measures, not forecasts. Volatility, zero-target downside deviation, and
  tracking error annualize by √252; beta is trailing portfolio/benchmark covariance divided by
  benchmark variance and is omitted when benchmark variance is effectively zero.
- **VaR breach:** realized hypothetical return strictly below negative stored VaR. Equality is not
  a breach. Realized loss is `max(0, -return)`.
- **Kupiec unconditional coverage:** likelihood-ratio comparison of the expected 5% breach
  probability with the observed rate. `REJECTED_5_PERCENT` means p-value below 0.05; otherwise the
  status is `NOT_REJECTED_5_PERCENT`, which is not model acceptance and does not test independence
  or breach clustering.
- **Risk contribution:** marginal contribution is `(covariance × weights) / portfolio volatility`;
  component contribution is weight × marginal contribution; percentage contribution is component
  divided by portfolio volatility. Components reconcile to annualized portfolio volatility and
  percentages to one. Negative hedge contributions are retained and zero-weight assets remain as
  zero components. Version 1 uses 504 observations, 25% diagonal shrinkage, and 252-day
  annualization as of the stored result date.
- **Historical stress:** cumulative proxy return from the close on the stored start date through the
  close on the end date. Portfolio impact is the sum of starting weight × asset holding-period
  return, with no interim rebalancing or cost. A modeled pre-CBIL cash component remains labeled.
- **Hypothetical stress:** starting weight × versioned illustrative asset-class shock. Assumptions
  are neither observed returns nor probability-calibrated forecasts. Contributions sum exactly to
  portfolio impact.
- **Stress impact:** sum of portfolio weights × applicable asset or sleeve shocks, before optional costs.
- **Turnover:** one-half of the sum of absolute trade weights unless the report explicitly labels a different convention.
- **Rebalancing snapshot:** hypothetical target weights compounded through the latest 252 common
  CAD total returns without interim trades, then normalized at the end. It is not observed holdings.
- **Band breach:** current weight strictly below the lower boundary or strictly above the upper
  boundary. Any breach triggers a full reset to target; otherwise all proposed trades are zero.
- **Estimated transaction cost:** sum of absolute trade weight × illustrative one-way cost bps /
  10,000, expressed as a fraction of NAV rather than money. Pre/post volatility uses the governed
  504-observation, 25%-diagonal-shrinkage annualized covariance estimate.

## Power BI export contracts

The Power BI workflow exports 17 explicitly selected and business-key-sorted UTF-8 CSV datasets plus a
deterministic JSON manifest. The package contains five dimensions (`portfolio`, `asset class`,
`asset`, `scenario`, and calendar date) and 12 allocation/performance/risk/stress/rebalancing fact
tables. Exact grains, model relationships, typing, and local-use restrictions are defined in
`powerbi/export_contract.md`.

Every required dataset must be non-empty with non-null unique business keys and an exact column
contract. Any governed `ERROR` blocks the entire package; warnings result in a visible `WARNING`
status. Performance, risk-contribution, and rebalancing as-of dates must match the request. CSV
content hashes and portable paths persist in `powerbi_export_log`; generated provider-derived files
remain under the ignored `data/powerbi_exports/` path and are not repository artifacts.

## Ingestion contracts

- The governed universe is loaded through a provider interface; Yahoo Finance is isolated to the live adapter and exact normalized requests are cached under `data/raw/`.
- Raw close and provider adjusted close are retained separately. Automatic provider adjustment and repair are disabled so transformations are not hidden.
- Identifiers, required columns, inclusive request dates, trading currency, duplicate dates, nulls, and non-positive prices are validated before loading.
- USD/CAD alignment is backward-only with a seven-calendar-day maximum. Missing prior FX observations fail clearly rather than using future information.
- Pre-CBIL cash returns use Bank of Canada series `V80691344`, simple ACT/365 accrual, and only yields published on or before the prior trading date. Weekly yields may carry backward-only for at most 14 calendar days.
- Modeled cash rows and observed CBIL rows carry distinct source labels and model flags. Modeled returns are exempt from the observed price-date alignment check but remain subject to all other return-quality checks.
- Existing identical database observations make reruns idempotent. A changed provider value for an existing asset-date fails as a revision requiring explicit review.
- Default tests use `tests/fixtures/market_data.csv` and never require network access. Downloaded provider data and database files are excluded from version control.

## Data-quality result fields

Every quality result should include `check_name`, `severity`, `entity_name`, `record_key`, `observed_value`, `expected_rule`, `detected_at`, and `pipeline_run_id`. Severity values are `ERROR`, `WARNING`, or `INFO`.

Implemented checks cover duplicate asset-date prices, non-positive adjusted prices, missing asset-class mappings, portfolio and benchmark weight totals/reconciliation, return dates without matching prices, active assets more than five calendar days behind the latest stored price, absolute daily returns above `0.25`, missing benchmark fields, unclassified performance lineage, and active-return reconciliation. Schema constraints normally prevent several structural defects; defensive checks remain visible for auditability and future controlled loading paths.

## Optimization analytical contracts

- **Return matrix:** Asset columns × common governed return dates, ordered by date and asset request order, containing only CAD `total_return_cad_v1` observations on or before the stated as-of date. Alignment diagnostics disclose source rows, complete common observations, incomplete dates removed, and modeled rows excluded.
- **Core sample:** May include separately flagged modeled pre-CBIL cash returns described in
  `reports/data_methodology.md`.
- **All-observed sample:** Excludes every modeled row before complete-case common-calendar alignment.
- **Covariance estimate:** Asset × asset annualized covariance matrix with explicit first/last observation dates, common observation count, lookback, diagonal-shrinkage intensity, and 252-day annualization factor.
- **Optimization result:** Method, ordered asset weights, annualized volatility, reconciled asset volatility contributions, objective value, maximum weight, Herfindahl weight concentration, binding constraints, and covariance-estimation lineage. Weights are model estimates and must not be presented as forecasts.
- **Accepted optimized definitions:** `RISK_PARITY_V1` and `MINIMUM_VOLATILITY_V1` use the 2026-07-17 as-of date, `portfolio_optimization_504d_diag25_v1`, and `optimized_bounds_v1`. Stored weights are basis-point-rounded model estimates that sum exactly to one. Risk parity assigns equal risk budgets to the seven risky assets and zero to CBIL; minimum volatility minimizes portfolio variance under the same limits.
- **Stress-resilient definition:** `STRESS_RESILIENT_V1` uses `defensive_sleeve_rule_v1` and exact governed sleeve targets of 35% public equity, 35% bonds, 20% real diversifiers, and 10% cash. It is a design assumption pending later scenario validation, not an observed or forecast result.
