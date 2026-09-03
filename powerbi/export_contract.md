# Power BI Export Contract

## Purpose

The reporting workflow produces a quality-gated local CSV package for the seven-page dashboard.
The exporter uses explicit columns from governed SQL relations, deterministic business-key
ordering, UTF-8 headers, SHA-256 checksums, and an idempotent DuckDB audit log. It performs no
dashboard-only finance calculations.

With GNU Make:

```text
make export-powerbi
```

Without GNU Make:

```powershell
python -m institutional_portfolio.reporting data/processed/portfolio.duckdb --output data/powerbi_exports --as-of 2026-07-17
```

The generated package is ignored because it contains derived market-provider observations. Do not
commit or redistribute it. Synthetic fixtures provide a reproducible dashboard example without
redistributing provider data.

## Quality and reproducibility gates

Before writing files, the exporter:

1. blocks on any `ERROR` in `vw_data_quality_checks`;
2. requires performance, risk-contribution, and rebalancing as-of dates to match the request;
3. validates exact columns/order, non-empty datasets, non-null keys, and unique keys;
4. sorts every file by its governed business key;
5. calculates SHA-256 and rejects changed content under an existing run identifier; and
6. writes a deterministic manifest and one audit row per CSV.

The governed 2026-07-17 package uses run `POWERBI_20260717_powerbi_export_v2` and methodology
`powerbi_export_v2`. It has `PASS` status, 17 datasets, 180,537 rows, and 17 distinct
checksums. A repeated run inserts zero log rows.

## Dataset grains

| Dataset | Grain | Rows |
|---|---|---:|
| `dim_portfolios` | One portfolio | 5 |
| `dim_asset_classes` | One asset class | 8 |
| `dim_assets` | One asset | 8 |
| `dim_scenarios` | One stress scenario | 7 |
| `dim_dates` | One calendar date across governed history | 3,846 |
| `fact_allocations` | Portfolio × effective date × asset × weight type × methodology | 37 |
| `fact_daily_returns` | Portfolio × interval end × sample × methodology | 17,305 |
| `fact_monthly_returns` | Portfolio × month × sample × methodology | 835 |
| `fact_performance_metrics` | Portfolio × as-of × sample × metric × methodology | 128 |
| `fact_drawdowns` | Portfolio × interval end × sample × methodology | 17,305 |
| `fact_rolling_risk` | Portfolio × date × window × metric × sample × methodology | 125,920 |
| `fact_var_backtests` | Portfolio × forecast × model × confidence × horizon × sample × methodology | 14,785 |
| `fact_var_backtest_summary` | Portfolio × ending forecast × model × confidence × horizon × sample × methodology | 10 |
| `fact_risk_contributions` | Portfolio × as-of × asset × methodology | 40 |
| `fact_stress_tests` | Scenario × portfolio × asset × methodology | 280 |
| `fact_rebalance_runs` | One eligible monitoring run | 2 |
| `fact_rebalance_trades` | Rebalance run × asset | 16 |

`fact_daily_returns`, `fact_monthly_returns`, and `fact_performance_metrics` expose
`source_return_methodology_version` so the performance chain remains traceable to
`total_return_cad_canadian_calendar_v2`.
`fact_rebalance_runs` exposes `weight_as_of_date`, `assumed_reset_date`,
`drift_return_start_date`, and `drift_observation_count` so the target definition and annual-reset
monitoring window cannot be confused.

## Semantic-model relationships

Use single-direction, one-to-many filters from dimensions to facts. Do not relate fact tables
directly, except that `fact_rebalance_runs[rebalance_run_id]` may filter its trade detail.

- `dim_portfolios[portfolio_id]` filters every portfolio-bearing fact.
- `dim_assets[asset_id]` filters allocations, contributions, stress, and rebalance trades.
- `dim_asset_classes[asset_class_id]` filters `dim_assets`.
- `dim_scenarios[scenario_id]` filters stress results.
- `dim_dates[calendar_date]` filters each time-series fact's governed primary date.

Disable Auto Date/Time and mark `dim_dates` as the date table. Secondary date relationships remain
inactive unless a deliberate measure activates them.

## Power BI typing and use

- Load dates as Date, flags as True/False, counts/windows as whole numbers, and analytical values
  as decimal numbers.
- Returns, weights, risks, losses, turnover, and costs are decimal fractions; format them without
  multiplying stored values.
- Keep `sample_mode` visible. `CORE` may include modeled pre-CBIL cash; `ALL_OBSERVED` is the
  ETF-only robustness sample.
- Use the governed monthly table for monthly visuals; do not sum interval returns.
- Label stress assumptions and current rebalancing weights as hypothetical, and recommendations as
  proposed rather than executed.
- Treat `assumed_reset_date` as a monitoring-method assumption, not an observed trade date.
