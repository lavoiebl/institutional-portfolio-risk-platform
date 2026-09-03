"""Command-line entry point for cached Yahoo market-data ingestion."""

import argparse
from datetime import date
from pathlib import Path

from institutional_portfolio.data_ingestion.pipeline import ingest_market_data
from institutional_portfolio.data_ingestion.provider import CachedProvider, YFinanceProvider
from institutional_portfolio.data_ingestion.rates import (
    BankOfCanadaValetProvider,
    CachedRateProvider,
)


def main() -> None:
    """Run a governed live ingestion into DuckDB."""
    parser = argparse.ArgumentParser(description="Ingest validated daily market data")
    parser.add_argument("database_path", type=Path)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2016, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date.today())
    parser.add_argument("--cache", type=Path, default=Path("data/raw/yahoo_cache"))
    args = parser.parse_args()

    provider = CachedProvider(YFinanceProvider(), args.cache)
    rate_provider = CachedRateProvider(
        BankOfCanadaValetProvider(), args.cache.parent / "bank_of_canada_cache"
    )
    summary = ingest_market_data(
        args.database_path,
        provider,
        args.start,
        args.end,
        rate_provider=rate_provider,
    )
    print(
        f"Loaded {summary.price_rows_inserted} prices and "
        f"{summary.valuation_rows_inserted} aligned CAD valuations and "
        f"{summary.return_rows_inserted} CAD returns plus "
        f"{summary.reference_rate_rows_inserted} reference rates for "
        f"{summary.assets_loaded} assets "
        f"({summary.first_date} to {summary.last_date}); run={summary.source_run_id}"
    )


if __name__ == "__main__":
    main()
