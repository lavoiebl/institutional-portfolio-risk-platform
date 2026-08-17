# Dashboard Build Guide

## Architecture

Power BI is the presentation layer for results calculated in Python and SQL. DAX selects,
compounds, and formats stored values; it does not redefine portfolio returns, risk measures,
scenario impacts, turnover, or transaction costs.

The semantic model contains 17 export-backed tables, a two-row sample selector, and a five-row
portfolio-comparison selector. Relationships are single-direction unless noted in
[`export_contract.md`](export_contract.md).

## Local setup

1. Run `make export-powerbi` to create the local CSV package in `data/powerbi_exports/`.
2. Open `powerbi/dashboard/PortfolioRisk.pbip` in Power BI Desktop.
3. Set the `ExportFolder` parameter to the absolute path of your local
   `data/powerbi_exports` directory.
4. Refresh the model and confirm that all 17 datasets load without errors.

The tracked semantic model uses `<PROJECT_ROOT>\data\powerbi_exports` as a portable placeholder.
Local export data and machine-specific parameter values should not be committed.

To rebuild the source-controlled semantic metadata, run:

```text
python powerbi/build_semantic_model.py
```

The builder creates the export-backed tables, helper dimensions, relationships, and presentation
measures. Power BI Desktop may add stable lineage tags when the project is saved.

## Model configuration

- Disable Auto Date/Time and mark `dim_dates[calendar_date]` as the date table.
- Use the table names and column types defined in `export_contract.md`.
- Hide technical identifiers, methodology fields, foreign keys, and unused lineage fields from
  report view while retaining them in the model.
- Keep `dim_portfolio_comparison` disconnected; its measures provide side-by-side comparisons.
- Use `CORE` as the default sample and retain `ALL_OBSERVED` as a visible robustness selector.
- Use `POLICY_V1` as the default portfolio except on Rebalancing, where the default is
  `BENCHMARK_60_40_V1`.
- Synchronize portfolio selection across the six portfolio-review pages and sample selection
  across Executive Overview, Performance, and Risk Dashboard. Keep scenario selection local to
  Stress Testing and the Rebalancing portfolio selector independent.

## Dashboard pages

### Executive Overview

Summarize annualized return, volatility, Sharpe ratio, maximum drawdown, VaR, expected shortfall,
allocation, and concise model or rebalancing signals. Keep the analysis date, CAD reporting
currency, selected portfolio, and sample visible.

### Asset Allocation

Compare target weights across portfolios and show target versus modeled current weights for the
selected portfolio. Include sleeve exposure and enough instrument detail to identify the ETF proxy
behind each allocation.

### Performance

Show cumulative growth, monthly returns, and selected absolute and benchmark-relative metrics.
Monthly visuals must use the stored monthly-return table rather than summing daily returns.

### Risk Dashboard

Show rolling volatility, downside risk, tracking error, beta, drawdown history, historical VaR and
expected shortfall, breaches, and unconditional-coverage results. VaR and expected shortfall use a
positive-loss convention; realized returns retain their natural sign.

### Risk Contribution

Compare capital weights with percentage contribution to volatility and aggregate contributions by
asset class. Display the covariance window and shrinkage assumptions used by the calculation.

### Stress Testing

Separate historical windows from hypothetical shocks. Show portfolio-level impacts alongside
asset or sleeve contributions, with contributions reconciling to the portfolio total.

### Rebalancing

Show current, target, lower-band, upper-band, and proposed post-trade weights. Include breaches,
proposed trades, one-way turnover, estimated cost, and pre/post modeled volatility. Clearly label
the current allocation as hypothetical and every recommendation as proposed rather than executed.

## Visual conventions

- Use the included theme and a 16:9, 1280 × 720 canvas.
- Keep the same page navigator position across all seven pages.
- Pair color with text, shape, or icons for gains, losses, warnings, and breaches.
- Use sentence-case titles, restrained gridlines, two decimal places for percentages, and three
  decimal places for p-values.
- Avoid decorative gauges, 3-D charts, crowded legends, and clipped table headers.
- Display the analysis date, CAD perspective, annualization convention, and benchmark in the page
  header or tooltips where relevant.

## Validation

After refreshing, verify that portfolio weights and risk contributions each sum to 100%, stress
contributions reconcile to scenario totals, proposed trades net to zero, and dashboard values agree
with their source SQL views. Check all pages at 100% display scaling and confirm that slicers do not
filter unrelated pages.
