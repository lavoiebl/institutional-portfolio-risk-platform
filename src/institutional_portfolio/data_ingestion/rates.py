"""Bank of Canada reference-rate providers and local request caching."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Protocol
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd

from institutional_portfolio.data_ingestion.models import RateData

TBILL_SERIES_ID = "V80691344"


class RateDataProvider(Protocol):
    """Interface for annualized reference-rate observations."""

    def fetch(self, series_id: str, start_date: date, end_date: date) -> RateData:
        """Return rate observations for an inclusive date interval."""


class BankOfCanadaValetProvider:
    """Retrieve public reference rates from the keyless Valet API."""

    base_url = "https://www.bankofcanada.ca/valet/observations"

    def fetch(self, series_id: str, start_date: date, end_date: date) -> RateData:
        """Fetch a Bank of Canada series and normalize percent values to decimals."""
        query = urlencode({"start_date": start_date.isoformat(), "end_date": end_date.isoformat()})
        request = Request(
            f"{self.base_url}/{series_id}/json?{query}",
            headers={"User-Agent": "institutional-portfolio-educational/0.1"},
        )
        with urlopen(request, timeout=30) as response:  # noqa: S310 - fixed official HTTPS host
            payload = json.load(response)
        observations = payload.get("observations", [])
        if not observations:
            raise ValueError(f"Bank of Canada returned no observations for {series_id}")
        records = [
            {
                "rate_date": observation["d"],
                "annualized_rate": float(observation[series_id]["v"]) / 100.0,
            }
            for observation in observations
            if series_id in observation
        ]
        return RateData(series_id=series_id, frame=pd.DataFrame.from_records(records))


class FixtureRateProvider:
    """Read deterministic reference-rate observations from a committed CSV fixture."""

    def __init__(self, fixture_path: str | Path) -> None:
        self.fixture_path = Path(fixture_path)

    def fetch(self, series_id: str, start_date: date, end_date: date) -> RateData:
        """Return one fixture series for an inclusive interval."""
        source = pd.read_csv(self.fixture_path, parse_dates=["rate_date"])
        required = {"series_id", "rate_date", "annualized_rate"}
        missing = required - set(source.columns)
        if missing:
            raise ValueError(f"Rate fixture is missing columns: {sorted(missing)}")
        selected = source.loc[
            (source["series_id"] == series_id)
            & (source["rate_date"].dt.date >= start_date)
            & (source["rate_date"].dt.date <= end_date),
            ["rate_date", "annualized_rate"],
        ].copy()
        if selected.empty:
            raise ValueError(f"Rate fixture contains no observations for {series_id}")
        return RateData(series_id=series_id, frame=selected)


class CachedRateProvider:
    """Cache normalized Bank of Canada responses by exact request parameters."""

    def __init__(self, upstream: RateDataProvider, cache_directory: str | Path) -> None:
        self.upstream = upstream
        self.cache_directory = Path(cache_directory)

    def fetch(self, series_id: str, start_date: date, end_date: date) -> RateData:
        """Return a cached response or persist a new normalized response."""
        cache_key = f"{series_id}|{start_date.isoformat()}|{end_date.isoformat()}"
        digest = hashlib.sha256(cache_key.encode("utf-8")).hexdigest()[:12]
        path = self.cache_directory / f"{series_id}_{start_date}_{end_date}_{digest}.csv"
        if path.is_file():
            return RateData(
                series_id=series_id,
                frame=pd.read_csv(path, parse_dates=["rate_date"]),
            )
        result = self.upstream.fetch(series_id, start_date, end_date)
        normalized = result.frame.copy()
        normalized["rate_date"] = pd.to_datetime(normalized["rate_date"])
        self.cache_directory.mkdir(parents=True, exist_ok=True)
        normalized.to_csv(path, index=False)
        return RateData(series_id=result.series_id, frame=normalized)
