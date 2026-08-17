"""Market-data providers and local immutable request caching."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Protocol

import pandas as pd

from institutional_portfolio.data_ingestion.models import MarketData

PRICE_COLUMNS = ["price_date", "raw_close", "adjusted_close"]


class MarketDataProvider(Protocol):
    """Interface implemented by live and deterministic data sources."""

    def fetch(self, symbol: str, start_date: date, end_date: date) -> MarketData:
        """Return normalized daily prices for an inclusive date interval."""


class YFinanceProvider:
    """Retrieve unmodified daily Yahoo observations through yfinance."""

    def fetch(self, symbol: str, start_date: date, end_date: date) -> MarketData:
        """Fetch raw and provider-adjusted closes without automatic repair."""
        try:
            import yfinance as yf  # type: ignore[import-untyped]
        except ImportError as exc:  # pragma: no cover - environment-specific
            raise RuntimeError('Install the data extra with: pip install -e ".[data]"') from exc

        instrument = yf.Ticker(symbol)
        history = instrument.history(
            start=start_date.isoformat(),
            end=(end_date + timedelta(days=1)).isoformat(),
            interval="1d",
            auto_adjust=False,
            actions=True,
            repair=False,
        )
        if history.empty:
            raise ValueError(f"Provider returned no observations for {symbol}")

        history = history.reset_index()
        date_column = "Date" if "Date" in history.columns else history.columns[0]
        frame = history.loc[:, [date_column, "Close", "Adj Close"]].rename(
            columns={
                date_column: "price_date",
                "Close": "raw_close",
                "Adj Close": "adjusted_close",
            }
        )
        metadata = instrument.get_history_metadata()
        currency = str(metadata.get("currency", "")).upper()
        return MarketData(symbol=symbol, currency=currency, frame=frame)


class FixtureCsvProvider:
    """Read deterministic multi-symbol observations from a committed CSV fixture."""

    def __init__(self, fixture_path: str | Path) -> None:
        self.fixture_path = Path(fixture_path)

    def fetch(self, symbol: str, start_date: date, end_date: date) -> MarketData:
        """Return one symbol from the fixture for an inclusive date interval."""
        source = pd.read_csv(self.fixture_path)
        required = {"symbol", "currency", *PRICE_COLUMNS}
        missing = required - set(source.columns)
        if missing:
            raise ValueError(f"Fixture is missing columns: {sorted(missing)}")

        source["price_date"] = pd.to_datetime(source["price_date"])
        selected = source.loc[
            (source["symbol"] == symbol)
            & (source["price_date"].dt.date >= start_date)
            & (source["price_date"].dt.date <= end_date)
        ].copy()
        if selected.empty:
            raise ValueError(f"Fixture contains no observations for {symbol}")
        currencies = selected["currency"].dropna().unique().tolist()
        if len(currencies) != 1:
            raise ValueError(f"Fixture must contain one currency for {symbol}")
        return MarketData(
            symbol=symbol,
            currency=str(currencies[0]).upper(),
            frame=selected.loc[:, PRICE_COLUMNS],
        )


class CachedProvider:
    """Cache normalized provider responses locally by exact request parameters."""

    def __init__(self, upstream: MarketDataProvider, cache_directory: str | Path) -> None:
        self.upstream = upstream
        self.cache_directory = Path(cache_directory)

    def fetch(self, symbol: str, start_date: date, end_date: date) -> MarketData:
        """Return an immutable cached response or fetch and cache a new response."""
        cache_key = f"{symbol}|{start_date.isoformat()}|{end_date.isoformat()}"
        digest = hashlib.sha256(cache_key.encode("utf-8")).hexdigest()[:12]
        safe_symbol = re.sub(r"[^A-Za-z0-9._-]", "_", symbol)
        stem = f"{safe_symbol}_{start_date}_{end_date}_{digest}"
        csv_path = self.cache_directory / f"{stem}.csv"
        metadata_path = self.cache_directory / f"{stem}.json"

        if csv_path.is_file() and metadata_path.is_file():
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            frame = pd.read_csv(csv_path, parse_dates=["price_date"])
            return MarketData(
                symbol=str(metadata["symbol"]),
                currency=str(metadata["currency"]),
                frame=frame,
            )

        result = self.upstream.fetch(symbol, start_date, end_date)
        normalized_frame = result.frame.copy()
        normalized_frame["price_date"] = pd.to_datetime(normalized_frame["price_date"])
        result = MarketData(result.symbol, result.currency, normalized_frame)
        self.cache_directory.mkdir(parents=True, exist_ok=True)
        result.frame.to_csv(csv_path, index=False)
        metadata_path.write_text(
            json.dumps(
                {
                    "symbol": result.symbol,
                    "currency": result.currency,
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return result
