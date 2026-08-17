# Data Methodology

## Sources and universe

The project uses daily adjusted prices from Yahoo Finance through a version-constrained
`yfinance` adapter. Downloaded observations are cached locally and are not committed. Default
tests use small synthetic fixtures and do not require network access.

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
substitute tickers. VTI and BND are converted to unhedged CAD returns using backward-aligned
USD/CAD observations; no future exchange rate is used.

Yahoo data is used for personal research and education. The adapter isolates provider-specific
logic so another licensed source can replace it without changing the analytical pipelines.

## Cash history

CBIL begins in April 2023, which is too late to include COVID and the 2022 inflation shock in a
complete ETF-only sample. The core sample therefore uses a blended cash history:

1. Before the first valid CBIL return, cash accrues using Bank of Canada three-month Treasury-bill
   series `V80691344`.
2. From CBIL inception onward, the model uses observed provider-adjusted CBIL returns.
3. Modeled rows are explicitly marked `BANK_OF_CANADA_V80691344_MODEL`; observed rows are marked
   `YAHOO_ADJUSTED_CBIL`.
4. A separate `ALL_OBSERVED` sample begins after all eight ETF histories overlap.

For a cash return ending on trading date `t`, only the latest yield published on or before the
previous trading date is eligible:

```text
modeled return = annualized decimal yield × actual calendar days / 365
```

The calculation uses simple ACT/365 accrual and permits a maximum 14-calendar-day backward carry.
It is a cash estimate, not a reconstructed CBIL total-return series, and excludes fees, spreads,
taxes, and tracking differences.

## Samples and interpretation

| Sample | Dates | Daily portfolio observations | Cash treatment |
|---|---|---:|---|
| `CORE` | 2016-01-06 to 2026-07-17 | 2,593 | Modeled pre-CBIL, then observed CBIL |
| `ALL_OBSERVED` | 2023-04-18 to 2026-07-17 | 798 | Observed ETF returns only |

The core sample is used for the primary historical analysis; the shorter all-observed sample is a
robustness check. Modeled cash performance is never described as observed CBIL performance.

## Data-quality controls

The DuckDB reporting layer checks asset mappings, duplicate observations, positive adjusted
prices, portfolio and benchmark totals, stale observations, extreme daily returns, missing
benchmark fields, return reconciliation, and methodology labels. Network access remains disabled
in the default test suite.

## References

- [yfinance documentation](https://ranaroussi.github.io/yfinance/)
- [Yahoo Finance terms](https://legal.yahoo.com/us/en/yahoo/terms/product-atos/apiforydn/index.html)
- [Bank of Canada Treasury-bill yields](https://www.bankofcanada.ca/rates/interest-rates/t-bill-yields/)
- [Bank of Canada Valet API](https://www.bankofcanada.ca/valet-api-how-to/)
