"""Validated market-data ingestion interfaces."""

from institutional_portfolio.data_ingestion.cash_proxy import (
    build_blended_cash_returns,
    validate_rate_data,
)
from institutional_portfolio.data_ingestion.pipeline import (
    ASSET_UNIVERSE,
    METHODOLOGY_VERSION,
    calculate_cad_returns,
    ingest_market_data,
    validate_market_data,
)
from institutional_portfolio.data_ingestion.provider import (
    CachedProvider,
    FixtureCsvProvider,
    MarketDataProvider,
    YFinanceProvider,
)
from institutional_portfolio.data_ingestion.rates import (
    TBILL_SERIES_ID,
    BankOfCanadaValetProvider,
    CachedRateProvider,
    FixtureRateProvider,
    RateDataProvider,
)

__all__ = [
    "ASSET_UNIVERSE",
    "METHODOLOGY_VERSION",
    "CachedProvider",
    "CachedRateProvider",
    "BankOfCanadaValetProvider",
    "FixtureCsvProvider",
    "FixtureRateProvider",
    "MarketDataProvider",
    "RateDataProvider",
    "TBILL_SERIES_ID",
    "YFinanceProvider",
    "calculate_cad_returns",
    "build_blended_cash_returns",
    "ingest_market_data",
    "validate_market_data",
    "validate_rate_data",
]
