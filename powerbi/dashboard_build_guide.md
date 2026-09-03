# Dashboard Build Guide

## Architecture

Power BI presents results calculated in Python and SQL. DAX selects, compounds, and formats stored
values; it does not redefine portfolio returns, risk measures, scenario impacts, turnover, or
transaction costs.

The semantic model contains 17 export-backed tables, a two-row sample selector, and a five-row
portfolio-comparison selector. Relationships follow [the export contract](export_contract.md).

## Local setup

1. Create the local export package:

   ```powershell
   python -m institutional_portfolio.reporting data/processed/portfolio.duckdb --output data/powerbi_exports --as-of 2026-07-17
   ```

   If GNU Make is installed, `make export-powerbi` is equivalent.
2. Open `powerbi/dashboard/PortfolioRisk.pbip` in Power BI Desktop on Windows.
3. Set `ExportFolder` to the absolute path of your local `data/powerbi_exports` directory.
4. Refresh and confirm that all 17 datasets load without errors.

The tracked model uses `<PROJECT_ROOT>\data\powerbi_exports` as a portable placeholder. Local
exports and machine-specific parameter values must not be committed.

To rebuild source-controlled semantic metadata:

```powershell
python powerbi/build_semantic_model.py
```

The builder creates export-backed tables, helper dimensions, relationships, and measures.

## Model configuration

- Disable Auto Date/Time and mark `dim_dates[calendar_date]` as the date table.
- Hide technical identifiers, methodology fields, foreign keys, and unused lineage fields while
  retaining them in the model.
- Keep `dim_portfolio_comparison` disconnected; its measures provide comparisons.
- Use `CORE` as the default sample and retain `ALL_OBSERVED` as a robustness selector.
- Use `POLICY_V1` as the default portfolio except on Rebalancing, where the default is
  `BENCHMARK_60_40_V1`.
- Synchronize portfolio selection across the six review pages and sample selection across
  Executive Overview, Performance, and Risk Dashboard.

## Dashboard pages

- **Executive Overview:** return, volatility, Sharpe, drawdown, VaR/ES, allocation, and monitoring
  signals.
- **Asset Allocation:** target comparisons and target versus hypothetical current weights.
- **Performance:** cumulative growth, monthly returns, and absolute/benchmark-relative metrics.
- **Risk Dashboard:** rolling risk, drawdowns, VaR/ES, breaches, and coverage diagnostics.
- **Risk Contribution:** capital weights and contribution to volatility by asset and sleeve.
- **Stress Testing:** historical and hypothetical impacts with reconciling contributions.
- **Rebalancing:** current/target/bands, proposed trades, turnover, cost, and pre/post risk. Every
  recommendation is proposed rather than executed; the assumed annual reset is not an observed
  transaction.

## Visual conventions

- Use the included theme and a 16:9, 1280 × 720 canvas.
- Keep the page navigator in the same position across all seven pages.
- Pair color with text, shape, or icons for gains, losses, warnings, and breaches.
- Use sentence-case titles, restrained gridlines, two decimal places for percentages, and three
  decimal places for p-values.
- Label the analysis date, CAD perspective, annualization convention, and benchmark.
- Keep deterministic demonstration pages visibly labeled `SYNTHETIC`.

## Validation

After refresh, verify that weights and risk contributions each sum to 100%, stress contributions
reconcile to scenario totals, proposed trades net to zero, and dashboard values agree with SQL
views. Check all seven pages for blank/error visuals, clipped text, stale portfolio IDs, and
unintended slicer interactions.
