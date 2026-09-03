"""Validated market-data ingestion interfaces."""

from institutional_portfolio.data_ingestion.cash_proxy import (
    build_blended_cash_returns,
    validate_rate_data,
)
from institutional_portfolio.data_ingestion.pipeline import (
    ASSET_UNIVERSE,
    MAXIMUM_FX_AGE_DAYS,
    MAXIMUM_PRICE_AGE_DAYS,
    METHODOLOGY_VERSION,
    OBSERVED_RETURN_SOURCE,
    VALUATION_CALENDAR_ID,
    align_cad_valuations,
    build_canadian_valuation_calendar,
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
    "MAXIMUM_FX_AGE_DAYS",
    "MAXIMUM_PRICE_AGE_DAYS",
    "METHODOLOGY_VERSION",
    "OBSERVED_RETURN_SOURCE",
    "VALUATION_CALENDAR_ID",
    "CachedProvider",
    "CachedRateProvider",
    "BankOfCanadaValetProvider",
    "FixtureCsvProvider",
    "FixtureRateProvider",
    "MarketDataProvider",
    "RateDataProvider",
    "TBILL_SERIES_ID",
    "YFinanceProvider",
    "align_cad_valuations",
    "build_canadian_valuation_calendar",
    "calculate_cad_returns",
    "build_blended_cash_returns",
    "ingest_market_data",
    "validate_market_data",
    "validate_rate_data",
]
