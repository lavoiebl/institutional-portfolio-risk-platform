# Institutional Multi-Asset Portfolio Construction and Risk Platform

A Python, DuckDB, SQL, and Power BI project for constructing, comparing, monitoring, and
stress-testing multi-asset portfolios from a CAD reporting perspective.

## Overview

I built this project to explore a transparent and reproducible portfolio process. The pipeline
validates market data, constructs five portfolio designs, calculates performance and risk,
evaluates stress scenarios, produces rebalancing recommendations, and exports a reporting model
for Power BI.

The focus is portfolio-level allocation and risk management rather than security selection or
return forecasting. Finance calculations live in reusable Python modules and explicit DuckDB
views; Power BI is the presentation layer.

## Highlights

- Eight liquid asset-class proxies translated into CAD total returns
- Five portfolio designs: policy, diversified 60/40, risk parity, minimum volatility, and
  defensive
- Long-only constraints with feasibility, concentration, binding-limit, and covariance
  sensitivity checks
- Performance, drawdown, rolling risk, tracking error, beta, historical VaR, and expected
  shortfall
- VaR breach matching and Kupiec unconditional-coverage testing
- Asset-level volatility contribution with exact portfolio reconciliation
- Historical stress windows and documented hypothetical scenarios
- Band-based rebalancing with turnover, cost, and pre/post-risk estimates
- DuckDB analytical views and 17 validated Power BI export datasets
- Seven-page Power BI dashboard with a deterministic synthetic demonstration
- Offline unit and integration tests

## Project flow

```text
Market data and reference rates
            |
            v
Validation, caching, and CAD return construction
            |
            v
DuckDB schema, quality controls, and reporting views
            |
            v
Portfolio construction and analytical pipelines
            |
            +----> Power BI export model and dashboard
            |
            +----> Portfolio analysis and written review
```

Runtime data and databases are created locally and excluded from version control. Deterministic
fixtures and synthetic dashboard examples make the project reproducible without redistributing
provider data.

## Asset universe

| Sleeve | Proxy | Role |
|---|---|---|
| Canadian equity | XIC.TO | Domestic growth assets |
| U.S. equity | VTI | U.S. growth assets |
| International equity | XEF.TO | Developed ex-North America growth assets |
| Canadian bonds | ZAG.TO | Core defensive fixed income |
| Global/U.S. bonds | BND | Fixed-income diversification |
| Gold | CGL.TO | Inflation and risk-off diversifier |
| Real estate | XRE.TO | Real-asset exposure |
| Cash / T-bills | CBIL.TO | Liquidity and capital preservation |

VTI and BND are modeled as unhedged CAD returns using backward-aligned USD/CAD observations.
Before CBIL history begins, the core sample uses a separately flagged cash estimate derived from
lagged Bank of Canada three-month Treasury-bill yields. A shorter all-observed sample is retained
as a robustness check.

## Methodology

The portfolio definitions are long-only and fully invested. Strategic portfolios use fixed
weights; risk parity and minimum volatility use a 504-observation covariance estimate with 25%
diagonal shrinkage after sensitivity analysis across multiple windows and shrinkage levels.
Optimized histories are explicitly labeled as in-sample backcasts.

Performance uses 252 trading days for annualization. The baseline tail-risk model is 95% one-day
historical VaR and expected shortfall using the previous 252 returns. Stress testing keeps observed
historical windows separate from illustrative hypothetical shocks. Rebalancing uses sleeve-specific
drift bands and produces proposed—not executed—trades.

Detailed assumptions are documented in:

- [Data and market inputs](reports/data_methodology.md)
- [Portfolio construction](reports/portfolio_construction.md)
- [Performance and risk](reports/performance_and_risk.md)
- [Stress testing and rebalancing](reports/stress_and_rebalancing.md)
- [Data dictionary](data_dictionary.md)

## Selected results

The primary analysis uses 2,593 common daily observations from 2016-01-06 through 2026-07-17.
These are historical backcasts and model estimates, not forecasts.

| Portfolio | Annualized return | Annualized volatility | Sharpe | Maximum drawdown |
|---|---:|---:|---:|---:|
| Diversified 60/40 | 8.15% | 10.21% | 0.63 | -21.23% |
| Policy | 8.30% | 9.77% | 0.67 | -21.12% |
| Risk parity | 5.93% | 7.50% | 0.55 | -16.78% |
| Minimum volatility | 4.94% | 6.43% | 0.48 | -14.99% |
| Defensive | 7.35% | 7.73% | 0.71 | -16.87% |

The 60/40 portfolio rejects correct unconditional 5% VaR coverage in the core sample, while the
other four portfolios do not reject at that threshold. Non-rejection is not treated as model
approval. The current 60/40 drift monitor flags one bond sleeve and proposes a full reset with
4.24% turnover and an estimated cost of 0.42 basis points.

The [institutional portfolio review](reports/institutional_portfolio_review.md) discusses the
results, trade-offs, and limitations in more detail.

## Power BI dashboard

The source-controlled Power BI Project contains seven pages: Executive Overview, Asset Allocation,
Performance, Risk Dashboard, Risk Contribution, Stress Testing, and Rebalancing.

![Synthetic Power BI Executive Overview](docs/images/powerbi-synthetic/executive-overview.png)

The committed screenshots use deterministic generated inputs and are visibly labeled
`SYNTHETIC`; they demonstrate the report design and are not observed investment results.

[Asset Allocation](docs/images/powerbi-synthetic/asset-allocation.png) ·
[Performance](docs/images/powerbi-synthetic/performance.png) ·
[Risk Dashboard](docs/images/powerbi-synthetic/risk-dashboard.png) ·
[Risk Contribution](docs/images/powerbi-synthetic/risk-contribution.png) ·
[Stress Testing](docs/images/powerbi-synthetic/stress-testing.png) ·
[Rebalancing](docs/images/powerbi-synthetic/rebalancing.png)

See the [dashboard build guide](powerbi/dashboard_build_guide.md) and
[export contract](powerbi/export_contract.md) for local setup and model details.

## Setup

Prerequisites are Python 3.11+ and, to open the dashboard, Power BI Desktop. GNU Make is optional.

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -e ".[dev,data]"
python -m pytest
```

The default test configuration disables Python network sockets. Tests use deterministic fixtures
and do not require credentials or downloaded market data.

## Running the pipeline

```text
make build-db
make ingest-data
make load-portfolios
make optimization-sensitivity
make performance
make risk
make risk-contribution
make var-backtest
make stress
make rebalance
make export-powerbi
```

`make export-powerbi` writes the ignored local CSV and manifest package under
`data/powerbi_exports/`. `make synthetic-powerbi-demo` creates deterministic local inputs and an
isolated PBIP copy for reproducing the synthetic dashboard examples.

## Repository structure

```text
.github/workflows/   Continuous integration
docs/images/         Synthetic Power BI screenshots
powerbi/             PBIP source, semantic model, theme, measures, and setup notes
reports/             Methodology and portfolio analysis
scripts/             Synthetic Power BI demonstration builder
sql/                 DuckDB schema and reporting views
src/                 Reusable Python package
tests/               Unit and integration tests with deterministic fixtures
```

## Testing

GitHub Actions runs the socket-disabled test suite on Python 3.11, 3.12, and 3.13, plus Ruff and
mypy with read-only repository permissions. Run the same checks locally:

```powershell
python -m ruff check .
python -m mypy src
python -m pytest
```

## Limitations

Yahoo Finance through `yfinance` is used for local research ingestion. Downloaded observations are
not committed or redistributed. ETF proxies introduce fees, tracking differences, inception-date
constraints, currency exposure, and possible survivorship bias. Historical relationships and
scenario assumptions are not forecasts. VaR is model-dependent and does not bound losses.
Optimization results are sensitive to inputs.

## License and disclaimer

Project source and documentation are licensed under the [MIT License](LICENSE), copyright 2026
Benjamin Lavoie.

This project is for research and educational purposes and is not investment advice.
