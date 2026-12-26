# Institutional Multi-Asset Portfolio Construction and Risk Platform

## Overview

I built this project to explore how different portfolio allocations trade off return and downside
risk for a Canadian investor. I compared four allocations with a diversified 60/40 benchmark over
2,644 Canadian valuation intervals from January 2016 to July 2026.

The minimum-volatility portfolio lost less from peak to trough than the benchmark (15.01% versus
21.23%), but it also earned a lower annualized return (5.11% versus 8.73%). I estimated its weights
using data from within the evaluation period, so this comparison describes an in-sample trade-off.

The [portfolio review](reports/institutional_portfolio_review.md) covers the full comparison,
benchmark-relative results, and limitations. The analysis runs in Python and SQL (DuckDB), with
Power BI for exploring the results.

## Selected results

Historical constant-weight results for January 6, 2016 through July 17, 2026. Both optimized
portfolios were evaluated in sample.

| Portfolio | Annualized return | Annualized volatility | Sharpe | Maximum drawdown |
|---|---:|---:|---:|---:|
| Diversified 60/40 | 8.73% | 10.17% | 0.69 | -21.23% |
| Policy | 8.92% | 9.73% | 0.73 | -21.12% |
| Risk parity | 6.20% | 7.47% | 0.59 | -16.84% |
| Minimum volatility | 5.11% | 6.40% | 0.51 | -15.01% |
| Defensive | 7.80% | 7.70% | 0.77 | -16.87% |

In the backtest, the 60/40 benchmark lost more than its forecast loss threshold on 141 of 2,392
intervals (5.9% versus 5% expected). The difference fell just short of statistical significance
at the 5% level in the Kupiec coverage test (*p* = 0.0506).

The 60/40 drift monitor flagged one bond holding outside its target band. The proposed rebalance
would require 4.42% turnover at an estimated cost of 0.45 basis points.

## Highlights

- Eight liquid asset-class proxies translated into CAD total returns
- Five portfolio designs: policy, diversified 60/40, risk parity, minimum volatility, and defensive
- Long-only constraints with feasibility, concentration, binding-limit, and covariance checks
- Performance, drawdown, rolling risk, tracking error, beta, historical VaR, and expected shortfall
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
Validation, caching, and CAD valuation-level alignment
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

## Methodology

Canadian and U.S. markets sometimes close on different days. To calculate unhedged CAD returns
for VTI and BND, I aligned adjusted prices and USD/CAD exchange rates to Canadian valuation
dates first, using observations dated on or before each valuation date. That carries U.S. price
moves on Canadian holidays into the next Canadian valuation interval.

To extend the comparison to years before the cash ETF (CBIL) launched, I estimated cash returns
from lagged Bank of Canada three-month Treasury bill yields and flagged those returns as modeled.
I repeated the comparison over 817 intervals using only observed ETF returns. That check also
covers a shorter, more recent period, so differences can reflect the sample period as well as
the cash treatment.

The portfolio definitions are long-only and fully invested. Strategic portfolios use fixed
weights. For risk parity and minimum volatility, I tested nine combinations of estimation windows
and covariance shrinkage. The reported allocations use the middle setting for both inputs
(504 intervals and 25% diagonal shrinkage).

Performance uses 252 Canadian valuation intervals for annualization. The baseline tail-risk model
is 95% one-interval historical VaR and expected shortfall using the previous 252 returns. Stress
testing keeps observed historical windows separate from illustrative hypothetical shocks.
Rebalancing uses sleeve-specific drift bands and produces proposed—not executed—trades. Its
monitoring snapshot assumes targets were reset immediately before the latest 252 return intervals;
the target-definition date and assumed-reset date are retained separately.

Detailed assumptions are documented in:

- [Data and market inputs](reports/data_methodology.md)
- [Portfolio construction](reports/portfolio_construction.md)
- [Performance and risk](reports/performance_and_risk.md)
- [Stress testing and rebalancing](reports/stress_and_rebalancing.md)
- [Data dictionary](data_dictionary.md)

## Power BI dashboard

The source-controlled Power BI Project contains seven pages: Executive Overview, Asset Allocation,
Performance, Risk Dashboard, Risk Contribution, Stress Testing, and Rebalancing.

The screenshots use synthetic data to demonstrate the report design.

![Synthetic Power BI Executive Overview](docs/images/powerbi-synthetic/executive-overview.png)

[Asset Allocation](docs/images/powerbi-synthetic/asset-allocation.png) ·
[Performance](docs/images/powerbi-synthetic/performance.png) ·
[Risk Dashboard](docs/images/powerbi-synthetic/risk-dashboard.png) ·
[Risk Contribution](docs/images/powerbi-synthetic/risk-contribution.png) ·
[Stress Testing](docs/images/powerbi-synthetic/stress-testing.png) ·
[Rebalancing](docs/images/powerbi-synthetic/rebalancing.png)

See the [dashboard build guide](powerbi/dashboard_build_guide.md) and
[export contract](powerbi/export_contract.md) for local setup and model details.

## Setup

Python 3.11+ is required. The analytical pipeline and tests are cross-platform; Power BI Desktop
is Windows-only and is needed only to open or refresh the dashboard. GNU Make is optional.

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -e ".[dev,data]"
python -m pytest
```

The default test configuration disables Python network sockets. Tests use deterministic fixtures
and do not require credentials or downloaded market data.

## Running the pipeline

With GNU Make:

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

Without GNU Make, run the equivalent modules directly:

```powershell
python -m institutional_portfolio.database data/processed/portfolio.duckdb
python -m institutional_portfolio.data_ingestion data/processed/portfolio.duckdb
python -m institutional_portfolio.portfolio_construction data/processed/portfolio.duckdb
python -m institutional_portfolio.portfolio_construction.sensitivity data/processed/portfolio.duckdb --as-of 2026-07-17
python -m institutional_portfolio.performance data/processed/portfolio.duckdb --as-of 2026-07-17 --sample-mode CORE
python -m institutional_portfolio.performance data/processed/portfolio.duckdb --as-of 2026-07-17 --sample-mode ALL_OBSERVED
python -m institutional_portfolio.risk data/processed/portfolio.duckdb --sample-mode CORE
python -m institutional_portfolio.risk data/processed/portfolio.duckdb --sample-mode ALL_OBSERVED
python -m institutional_portfolio.risk data/processed/portfolio.duckdb --analysis contribution --as-of 2026-07-17
python -m institutional_portfolio.risk data/processed/portfolio.duckdb --analysis backtest --sample-mode CORE
python -m institutional_portfolio.risk data/processed/portfolio.duckdb --analysis backtest --sample-mode ALL_OBSERVED
python -m institutional_portfolio.stress_testing data/processed/portfolio.duckdb --as-of 2026-07-17
python -m institutional_portfolio.rebalancing data/processed/portfolio.duckdb --as-of 2026-07-17
python -m institutional_portfolio.reporting data/processed/portfolio.duckdb --output data/powerbi_exports --as-of 2026-07-17
```

The Power BI export writes the ignored local CSV and manifest package under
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
constraints, currency exposure, and possible survivorship bias. A Canadian valuation calendar
compresses price paths that occur entirely while Canada is closed. Historical relationships and
scenario assumptions are not forecasts. VaR is model-dependent and does not bound losses.
Optimization results are sensitive to inputs.

## License and disclaimer

Project source and documentation are licensed under the [MIT License](LICENSE), copyright 2026
Benjamin Lavoie.

This project is for research and educational purposes and is not investment advice.
