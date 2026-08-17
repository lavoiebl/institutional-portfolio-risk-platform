# Power BI Export Contract

## Purpose

The reporting workflow produces a quality-gated, local CSV package for the seven-page dashboard. The exporter
uses explicit columns from governed SQL relations, deterministic business-key ordering, UTF-8 CSV
headers, SHA-256 checksums, and an idempotent DuckDB audit log. It performs no dashboard-only
finance calculations.

Run:

```text
make export-powerbi
```

The default package is written to `data/powerbi_exports/`, which is ignored because it contains
derived market-provider observations. Do not commit or redistribute these generated files. The
synthetic fixtures and code provide a reproducible example without redistributing provider data.

## Quality and reproducibility gates

Before writing files, the exporter:

1. blocks on any `ERROR` in `vw_data_quality_checks` and records `WARNING` when only warnings exist;
2. requires the performance, risk-contribution, and rebalancing as-of dates to match the request;
3. validates exact column names and order, non-empty datasets, non-null keys, and unique keys;
4. sorts every file by its governed business key;
5. calculates a SHA-256 checksum and rejects changed content under an existing run identifier; and
6. writes a deterministic `powerbi_export_manifest.json` and one audit row per CSV.

The governed 2026-07-17 package has `PASS` status, 17 datasets, 176,714 rows, and 17 distinct
checksums. A repeated run inserts zero log rows.

## Dataset grains

| Dataset | Grain | 2026-07-17 rows |
|---|---|---:|
| `dim_portfolios` | One portfolio | 5 |
| `dim_asset_classes` | One asset class | 8 |
| `dim_assets` | One asset | 8 |
| `dim_scenarios` | One stress scenario | 7 |
| `dim_dates` | One calendar date across the governed return history | 3,846 |
| `fact_allocations` | Portfolio × effective date × asset × weight type × methodology | 37 |
| `fact_daily_returns` | Portfolio × return date × sample × methodology | 16,955 |
| `fact_monthly_returns` | Portfolio × month × sample × methodology | 835 |
| `fact_performance_metrics` | Portfolio × as-of × sample × metric × methodology | 128 |
| `fact_drawdowns` | Portfolio × date × sample × methodology | 16,955 |
| `fact_rolling_risk` | Portfolio × date × window × metric × sample × methodology | 123,120 |
| `fact_var_backtests` | Portfolio × forecast × model × confidence × horizon × sample × methodology | 14,435 |
| `fact_var_backtest_summary` | Portfolio × ending forecast × model × confidence × horizon × sample × methodology | 10 |
| `fact_risk_contributions` | Portfolio × as-of × asset × methodology | 40 |
| `fact_stress_tests` | Scenario × portfolio × asset × methodology | 280 |
| `fact_rebalance_runs` | One rebalance monitoring run | 5 |
| `fact_rebalance_trades` | Rebalance run × asset | 40 |

## Semantic-model relationships

Use single-direction, one-to-many filters from dimensions to facts. Do not relate fact tables
directly to one another.

- `dim_portfolios[portfolio_id]` filters every portfolio-bearing fact.
- `dim_assets[asset_id]` filters allocations, risk contributions, stress tests, and rebalance trades.
- `dim_asset_classes[asset_class_id]` filters `dim_assets`; keep this relationship single-direction.
- `dim_scenarios[scenario_id]` filters `fact_stress_tests`.
- `dim_dates[calendar_date]` filters the primary date of each time-series fact: `return_date`,
  `month_start`, `as_of_date`, `drawdown_date`, `metric_date`, or `forecast_date` as applicable.
- `fact_rebalance_runs[rebalance_run_id]` may filter `fact_rebalance_trades` as the sole governed
  header/detail relationship. Do not enable bidirectional filtering.

Disable Power BI Auto Date/Time and mark `dim_dates` as the date table. Where a fact has secondary
dates, keep those relationships inactive and activate them only in a deliberate measure.

## Power BI typing and use

- Load date fields as Date, flags as True/False, counts/windows as whole numbers, and analytical
  values as decimal numbers.
- Returns, weights, risks, losses, turnover, and costs are decimal fractions; format them as
  percentages or basis points without multiplying the stored values.
- Use `sample_mode` visibly. `CORE` may include modeled pre-CBIL cash; `ALL_OBSERVED` is the ETF-only
  robustness sample.
- Use the governed monthly-return table for monthly visuals; do not sum daily returns.
- Treat long-form metric names and units as governed labels. DAX should select or present them, not
  recalculate their finance definitions.
- Label stress assumptions and current rebalancing weights as hypothetical, and rebalancing status
  as proposed rather than executed.
