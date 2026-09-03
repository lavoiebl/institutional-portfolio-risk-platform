# Data Methodology

## Sources and universe

The project uses daily adjusted prices from Yahoo Finance through a version-constrained
`yfinance` adapter. Downloaded observations are cached locally and are not committed. Tests use
small deterministic fixtures and do not require network access.

| Sleeve | Proxy | Trading currency |
|---|---|---|
| Canadian equity | XIC.TO | CAD |
| U.S. equity | VTI | USD |
| International equity | XEF.TO | CAD |
| Canadian bonds | ZAG.TO | CAD |
| U.S. aggregate bonds | BND | USD |
| Gold | CGL.TO | CAD |
| Canadian real estate | XRE.TO | CAD |
| Cash / T-bills | CBIL.TO | CAD |

The ingestion layer retains raw and adjusted close separately, records currency and retrieval
metadata, rejects duplicate or non-positive observations, and does not silently repair prices or
substitute tickers. Returns use `total_return_cad_canadian_calendar_v2`.

Yahoo data is used for personal research and education. The adapter isolates provider-specific
logic so another licensed source can replace it without changing the analytical pipelines.

## Cash history

CBIL begins in April 2023, which is too late to include COVID and the 2022 inflation shock in a
complete ETF-only sample. The core sample therefore uses a blended cash history:

1. Before the first valid CBIL return, cash accrues using Bank of Canada three-month Treasury-bill
   series `V80691344`.
2. From CBIL inception onward, the model uses observed provider-adjusted CBIL returns.
3. Modeled rows are marked `BANK_OF_CANADA_V80691344_MODEL`; observed rows are marked
   `YAHOO_ADJUSTED_CBIL_CANADIAN_CALENDAR`.
4. A separate `ALL_OBSERVED` sample begins after all eight ETF histories overlap.

For a cash return ending on Canadian valuation date `t`, only the latest yield published on or
before the preceding valuation date is eligible:

```text
modeled return = annualized decimal yield × actual calendar days / 365
```

The calculation uses simple ACT/365 accrual and permits a maximum 14-calendar-day backward carry.
Provider trading-date labels remain local dates, so elapsed-day accrual is correct across
weekends, holidays, and daylight-saving transitions. It is a cash estimate, not a reconstructed
CBIL total-return series, and excludes fees, spreads, taxes, and tracking differences.

## Canadian valuation calendar and currency translation

Portfolio intervals are defined by observed XIC.TO dates, used as the Canadian-market reference
calendar. Dates observed for another Canadian-listed proxy but missing from XIC.TO cause ingestion
to fail; this detects an asymmetric reference-series omission that would otherwise delete a
domestic session. A session missing from all downloaded Canadian proxy series cannot be identified
without an authoritative exchange calendar.

Adjusted valuation levels, rather than already-calculated returns, are aligned to every Canadian
valuation date before returns are calculated:

1. A Canadian-listed proxy must have a same-date adjusted close. Missing domestic observations are
   errors and are not converted to artificial zero returns.
2. For VTI and BND, the latest adjusted close dated on or before the valuation date is carried for
   at most seven calendar days. The two proxies must agree on U.S.-market coverage during their
   shared history.
3. The latest USD/CAD level dated on or before each valuation date is independently aligned with a
   seven-calendar-day limit. CAD value is the aligned U.S.-dollar level multiplied by USD/CAD.
4. Returns are calculated from successive aligned CAD values. Source price and FX dates, ages,
   currency, and calendar identity are persisted in `asset_valuations`.

No later-dated price, FX level, or yield is eligible. A Canada-only session may have an FX-only
return for a U.S.-listed proxy. Price movement on a U.S.-only session is compounded into the next
Canadian endpoint rather than discarded. This preserves endpoint wealth, but a round trip
completed entirely while Canada is closed is intentionally compressed and will not appear as an
intra-closure drawdown or VaR observation. Each return is therefore one Canadian valuation
interval, which may span multiple calendar days.

Yahoo observations are date-level end-of-day data. Same-date price and FX use is an end-of-day
translation convention; it does not claim an intraday synchronized executable mark.

## Samples and interpretation

| Sample | Dates | Portfolio intervals | Cash treatment |
|---|---|---:|---|
| `CORE` | 2016-01-06 to 2026-07-17 | 2,644 | Modeled pre-CBIL, then observed CBIL |
| `ALL_OBSERVED` | 2023-04-18 to 2026-07-17 | 817 | Observed ETF returns only |

The corresponding asset-return matrices contain 2,645 `CORE` endpoints and 818
`ALL_OBSERVED` endpoints. Performance begins one endpoint later because the first endpoint
supplies lagged risk-free and interval state rather than a stored portfolio observation.

The core sample is used for the primary analysis; the shorter all-observed sample is a robustness
check. Modeled cash performance is never described as observed CBIL performance. Once a sample is
eligible, an incomplete interior date is an error rather than a row silently removed by the
return-matrix layer.

## Data-quality controls

The DuckDB reporting layer checks asset mappings, duplicates, positive adjusted prices, causal and
age-bounded price/FX/yield lineage, source-price-to-valuation reconciliation, CAD valuation
arithmetic, observed return arithmetic, modeled-cash ACT/365 arithmetic, portfolio and benchmark
totals, source-methodology chains, active-return arithmetic, rebalancing reset/interval lineage,
and export contracts. The governed 2026-07-17 database has zero quality findings.

## References

- [yfinance documentation](https://ranaroussi.github.io/yfinance/)
- [Yahoo Finance terms](https://legal.yahoo.com/us/en/yahoo/terms/product-atos/apiforydn/index.html)
- [Bank of Canada Treasury-bill yields](https://www.bankofcanada.ca/rates/interest-rates/t-bill-yields/)
- [Bank of Canada Valet API](https://www.bankofcanada.ca/valet-api-how-to/)
