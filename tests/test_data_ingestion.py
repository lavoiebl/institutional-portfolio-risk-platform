"""Deterministic tests for cached ingestion and CAD total returns."""

from datetime import date
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from institutional_portfolio.data_ingestion import (
    CachedProvider,
    FixtureCsvProvider,
    FixtureRateProvider,
    align_cad_valuations,
    build_blended_cash_returns,
    calculate_cad_returns,
    ingest_market_data,
    validate_market_data,
)
from institutional_portfolio.data_ingestion.models import MarketData

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "market_data.csv"
RATE_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "tbill_rates.csv"
START_DATE = date(2024, 1, 2)
END_DATE = date(2024, 1, 4)


class CountingProvider:
    """Minimal provider used to verify cache reuse."""

    def __init__(self) -> None:
        self.calls = 0

    def fetch(self, symbol: str, start_date: date, end_date: date) -> MarketData:
        self.calls += 1
        frame = pd.DataFrame(
            {
                "price_date": [start_date, end_date],
                "raw_close": [100.0, 101.0],
                "adjusted_close": [99.0, 100.0],
            }
        )
        return MarketData(symbol=symbol, currency="CAD", frame=frame)


def test_cached_provider_reuses_exact_request(tmp_path: Path) -> None:
    """A repeated request is served locally without another upstream call."""
    upstream = CountingProvider()
    provider = CachedProvider(upstream, tmp_path / "cache")

    first = provider.fetch("TEST.TO", START_DATE, END_DATE)
    second = provider.fetch("TEST.TO", START_DATE, END_DATE)

    assert upstream.calls == 1
    pd.testing.assert_frame_equal(
        first.frame.reset_index(drop=True), second.frame.reset_index(drop=True), check_dtype=False
    )


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda frame: pd.concat([frame, frame.iloc[[0]]]), "duplicate dates"),
        (lambda frame: frame.assign(adjusted_close=[100.0, 0.0]), "non-positive"),
    ],
)
def test_validation_rejects_invalid_observations(mutation: object, message: str) -> None:
    """Duplicate dates and invalid prices fail before database loading."""
    base = pd.DataFrame(
        {
            "price_date": [START_DATE, END_DATE],
            "raw_close": [100.0, 101.0],
            "adjusted_close": [100.0, 101.0],
        }
    )
    invalid = mutation(base)  # type: ignore[operator]
    data = MarketData("TEST.TO", "CAD", invalid)

    with pytest.raises(ValueError, match=message):
        validate_market_data(data, "TEST.TO", "CAD", START_DATE, END_DATE)


def test_validation_preserves_provider_labeled_dates_across_timezones() -> None:
    """Trading-date labels survive differing offsets and daylight-saving changes."""
    frame = pd.DataFrame(
        {
            "price_date": [
                "2024-01-02 00:00:00-05:00",
                "2024-07-02 00:00:00-04:00",
            ],
            "raw_close": [100.0, 101.0],
            "adjusted_close": [100.0, 101.0],
        }
    )

    result = validate_market_data(
        MarketData("TEST.TO", "CAD", frame),
        "TEST.TO",
        "CAD",
        date(2024, 1, 2),
        date(2024, 7, 2),
    )

    assert result["price_date"].dt.date.tolist() == [date(2024, 1, 2), date(2024, 7, 2)]


def test_usd_returns_include_unhedged_fx_movement() -> None:
    """USD asset returns reflect both adjusted-price and USD/CAD changes."""
    provider = FixtureCsvProvider(FIXTURE_PATH)
    usd = validate_market_data(
        provider.fetch("VTI", START_DATE, END_DATE), "VTI", "USD", START_DATE, END_DATE
    )
    fx = validate_market_data(
        provider.fetch("CAD=X", START_DATE, END_DATE),
        "CAD=X",
        "CAD",
        START_DATE,
        END_DATE,
    )

    valuations = align_cad_valuations(
        usd,
        "USD",
        pd.Series(pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"])),
        fx,
    )
    result = calculate_cad_returns(valuations)

    assert result["daily_return"].iloc[0] == pytest.approx((99.0 * 1.36) / (98.0 * 1.35) - 1)
    assert result["daily_return"].iloc[1] == pytest.approx((100.0 * 1.34) / (99.0 * 1.36) - 1)


def test_blended_cash_uses_lagged_model_then_observed_cbil() -> None:
    """The cash history switches sources without overlap or future-rate use."""
    reference_dates = pd.Series(pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]))
    rates = pd.DataFrame(
        {
            "rate_date": pd.to_datetime(["2023-12-27", "2024-01-03"]),
            "annualized_rate": [0.05, 0.01],
        }
    )
    observed = pd.DataFrame(
        {"price_date": pd.to_datetime(["2024-01-04"]), "daily_return": [0.0002]}
    )

    result = build_blended_cash_returns(reference_dates, rates, observed)

    assert result["price_date"].dt.date.tolist() == [date(2024, 1, 3), date(2024, 1, 4)]
    assert result["daily_return"].iloc[0] == pytest.approx(0.05 / 365.0)
    assert result["is_model_estimate"].tolist() == [True, False]
    assert result["return_source"].tolist() == [
        "BANK_OF_CANADA_V80691344_MODEL",
        "YAHOO_ADJUSTED_CBIL_CANADIAN_CALENDAR",
    ]


def test_fixture_pipeline_loads_duckdb_and_is_idempotent(tmp_path: Path) -> None:
    """The full governed universe loads with CAD returns and clean quality results."""
    database_path = tmp_path / "ingestion.duckdb"
    provider = FixtureCsvProvider(FIXTURE_PATH)
    rate_provider = FixtureRateProvider(RATE_FIXTURE_PATH)

    first = ingest_market_data(
        database_path,
        provider,
        START_DATE,
        END_DATE,
        source_run_id="FIXTURE_RUN_1",
        rate_provider=rate_provider,
    )
    second = ingest_market_data(
        database_path,
        provider,
        START_DATE,
        END_DATE,
        source_run_id="FIXTURE_RUN_2",
        rate_provider=rate_provider,
    )

    with duckdb.connect(str(database_path)) as connection:
        asset_count = connection.execute("SELECT COUNT(*) FROM assets").fetchone()[0]
        price_count = connection.execute("SELECT COUNT(*) FROM prices").fetchone()[0]
        valuation_count = connection.execute(
            "SELECT COUNT(*) FROM asset_valuations"
        ).fetchone()[0]
        return_count = connection.execute("SELECT COUNT(*) FROM daily_returns").fetchone()[0]
        reference_rate_count = connection.execute(
            "SELECT COUNT(*) FROM reference_rates"
        ).fetchone()[0]
        currencies = connection.execute(
            "SELECT DISTINCT reporting_currency FROM daily_returns"
        ).fetchall()
        quality_count = connection.execute(
            "SELECT COUNT(*) FROM vw_data_quality_checks"
        ).fetchone()[0]
        cash_lineage = connection.execute(
            "SELECT return_source, is_model_estimate FROM daily_returns "
            "WHERE asset_id = 'CBIL' ORDER BY return_date"
        ).fetchall()

    assert first.assets_loaded == 8
    assert first.price_rows_inserted == 23
    assert first.valuation_rows_inserted == 23
    assert first.return_rows_inserted == 16
    assert first.reference_rate_rows_inserted == 2
    assert second.price_rows_inserted == 0
    assert second.valuation_rows_inserted == 0
    assert second.return_rows_inserted == 0
    assert second.reference_rate_rows_inserted == 0
    assert asset_count == 8
    assert price_count == 23
    assert valuation_count == 23
    assert return_count == 16
    assert reference_rate_count == 2
    assert currencies == [("CAD",)]
    assert quality_count == 0
    assert cash_lineage == [
        ("BANK_OF_CANADA_V80691344_MODEL", True),
        ("YAHOO_ADJUSTED_CBIL_CANADIAN_CALENDAR", False),
    ]
