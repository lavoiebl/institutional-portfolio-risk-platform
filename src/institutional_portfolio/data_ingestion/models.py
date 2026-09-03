"""Typed contracts for normalized market data."""

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class AssetSpec:
    """Governed metadata for one investable proxy."""

    asset_id: str
    ticker: str
    asset_name: str
    asset_class_id: str
    asset_class_name: str
    trading_currency: str


@dataclass(frozen=True)
class MarketData:
    """Normalized daily price observations returned by a provider."""

    symbol: str
    currency: str
    frame: pd.DataFrame


@dataclass(frozen=True)
class RateData:
    """Normalized annualized reference-rate observations."""

    series_id: str
    frame: pd.DataFrame


@dataclass(frozen=True)
class IngestionSummary:
    """Auditable counts returned by a completed ingestion run."""

    source_run_id: str
    price_rows_inserted: int
    valuation_rows_inserted: int
    return_rows_inserted: int
    reference_rate_rows_inserted: int
    assets_loaded: int
    first_date: str
    last_date: str
