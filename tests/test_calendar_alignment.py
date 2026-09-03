"""Financial-invariant tests for cross-market valuation-calendar alignment."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from institutional_portfolio.data_ingestion.cash_proxy import build_blended_cash_returns
from institutional_portfolio.data_ingestion.models import MarketData
from institutional_portfolio.data_ingestion.pipeline import (
    ASSET_UNIVERSE,
    VALUATION_CALENDAR_ID,
    align_cad_valuations,
    build_canadian_valuation_calendar,
    calculate_cad_returns,
    ingest_market_data,
)


def _levels(dates: list[str], values: list[float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "price_date": pd.to_datetime(dates),
            "adjusted_close": values,
        }
    )


def _calendar(*dates: str) -> pd.Series:
    return pd.Series(pd.to_datetime(list(dates)), name="valuation_date")


def _wealth(returns: pd.Series) -> float:
    return float((1.0 + returns).prod())


def test_us_only_session_is_compounded_into_next_canadian_endpoint() -> None:
    """A U.S.-holiday move cannot disappear when Canada is closed."""
    usd_prices = _levels(
        ["2024-06-28", "2024-07-01", "2024-07-02"],
        [100.0, 110.0, 121.0],
    )
    fx = _levels(["2024-06-28", "2024-07-02"], [1.0, 1.0])

    valuations = align_cad_valuations(
        usd_prices, "USD", _calendar("2024-06-28", "2024-07-02"), fx
    )
    returns = calculate_cad_returns(valuations)

    assert returns["daily_return"].tolist() == pytest.approx([0.21])
    assert _wealth(returns["daily_return"]) == pytest.approx(121.0 / 100.0)


def test_canada_only_session_carries_foreign_level_without_losing_wealth() -> None:
    """A closed foreign market contributes zero local-price return, then catches up."""
    usd_prices = _levels(["2024-07-03", "2024-07-05"], [100.0, 110.0])
    fx = _levels(["2024-07-03", "2024-07-05"], [1.0, 1.0])
    valuation_dates = _calendar("2024-07-03", "2024-07-04", "2024-07-05")

    valuations = align_cad_valuations(usd_prices, "USD", valuation_dates, fx)
    returns = calculate_cad_returns(valuations)

    assert valuations["source_price_date"].dt.date.tolist() == [
        date(2024, 7, 3),
        date(2024, 7, 3),
        date(2024, 7, 5),
    ]
    assert valuations["price_age_days"].tolist() == [0, 1, 0]
    assert returns["daily_return"].tolist() == pytest.approx([0.0, 0.10])
    assert _wealth(returns["daily_return"]) == pytest.approx(110.0 / 100.0)


def test_canada_only_session_can_have_fx_only_return() -> None:
    """Carrying a U.S. close still permits causal same-day currency translation."""
    usd_prices = _levels(["2024-07-03", "2024-07-05"], [100.0, 100.0])
    fx = _levels(
        ["2024-07-03", "2024-07-04", "2024-07-05"],
        [1.30, 1.31, 1.32],
    )
    valuation_dates = _calendar("2024-07-03", "2024-07-04", "2024-07-05")

    valuations = align_cad_valuations(usd_prices, "USD", valuation_dates, fx)
    returns = calculate_cad_returns(valuations)

    assert returns["daily_return"].iloc[0] == pytest.approx(1.31 / 1.30 - 1.0)
    assert _wealth(returns["daily_return"]) == pytest.approx(1.32 / 1.30)


def test_consecutive_closures_and_weekend_preserve_endpoint_wealth() -> None:
    """Multiple carried days stay causal and retain the next observed endpoint."""
    usd_prices = _levels(["2024-12-20", "2024-12-24"], [100.0, 104.0])
    fx = _levels(["2024-12-20", "2024-12-24"], [1.40, 1.40])
    valuation_dates = _calendar("2024-12-20", "2024-12-23", "2024-12-24")

    valuations = align_cad_valuations(usd_prices, "USD", valuation_dates, fx)
    returns = calculate_cad_returns(valuations)

    assert valuations["price_age_days"].tolist() == [0, 3, 0]
    assert returns["daily_return"].tolist() == pytest.approx([0.0, 0.04])
    assert _wealth(returns["daily_return"]) == pytest.approx(104.0 / 100.0)


def test_alignment_is_backward_only_and_rejects_future_only_fx() -> None:
    """No valuation may consume a price or FX observation from a later date."""
    usd_prices = _levels(["2024-01-02", "2024-01-03"], [100.0, 101.0])
    future_fx = _levels(["2024-01-03"], [1.35])

    with pytest.raises(ValueError, match="No prior USD/CAD level"):
        align_cad_valuations(
            usd_prices,
            "USD",
            _calendar("2024-01-02", "2024-01-03"),
            future_fx,
        )


def test_staleness_tolerance_accepts_seven_days_and_rejects_eight() -> None:
    """Foreign price and FX carry are bounded by explicit calendar-day ages."""
    source = _levels(["2024-01-01"], [100.0])
    fx = _levels(["2024-01-01"], [1.35])

    accepted = align_cad_valuations(
        source, "USD", _calendar("2024-01-08"), fx, allow_leading_missing=False
    )
    assert accepted.loc[0, "price_age_days"] == 7
    assert accepted.loc[0, "fx_age_days"] == 7

    with pytest.raises(ValueError, match="price within tolerance"):
        align_cad_valuations(
            source, "USD", _calendar("2024-01-09"), fx, allow_leading_missing=False
        )

    fresh_price = _levels(["2024-01-09"], [100.0])
    with pytest.raises(ValueError, match="USD/CAD level within tolerance"):
        align_cad_valuations(
            fresh_price,
            "USD",
            _calendar("2024-01-09"),
            fx,
            allow_leading_missing=False,
        )


def test_canadian_price_cannot_be_carried_across_a_valuation_session() -> None:
    """An unexpected missing domestic bar is an error, not a zero return."""
    canadian_prices = _levels(["2024-01-02", "2024-01-04"], [100.0, 101.0])

    with pytest.raises(ValueError, match="Missing Canadian-listed price"):
        align_cad_valuations(
            canadian_prices,
            "CAD",
            _calendar("2024-01-02", "2024-01-03", "2024-01-04"),
        )


def test_reference_calendar_is_cross_checked_against_canadian_assets() -> None:
    """A missing XIC session cannot silently remove an observed Canadian session."""
    frames: dict[str, pd.DataFrame] = {}
    for asset in ASSET_UNIVERSE:
        frames[asset.asset_id] = _levels(["2024-01-02", "2024-01-04"], [100.0, 101.0])
    frames["XEF"] = _levels(
        ["2024-01-02", "2024-01-03", "2024-01-04"], [100.0, 100.5, 101.0]
    )

    with pytest.raises(ValueError, match="missing Canadian session 2024-01-03"):
        build_canadian_valuation_calendar(frames)


def test_us_price_carry_requires_consistent_market_closure_evidence() -> None:
    """One missing U.S. proxy on a Canadian session is treated as a data gap."""
    frames: dict[str, pd.DataFrame] = {}
    for asset in ASSET_UNIVERSE:
        frames[asset.asset_id] = _levels(
            ["2024-07-03", "2024-07-04", "2024-07-05"], [100.0, 100.5, 101.0]
        )
    frames["BND"] = _levels(["2024-07-03", "2024-07-05"], [100.0, 101.0])

    with pytest.raises(ValueError, match="coverage on Canadian valuation date 2024-07-04"):
        build_canadian_valuation_calendar(frames)

    frames["VTI"] = _levels(["2024-07-03", "2024-07-05"], [100.0, 101.0])
    result = build_canadian_valuation_calendar(frames)
    assert result.dt.date.tolist() == [date(2024, 7, 3), date(2024, 7, 4), date(2024, 7, 5)]


def test_alignment_lineage_is_sorted_unique_and_in_expected_units() -> None:
    """Aligned records expose causal source dates, ages, units, and calendar identity."""
    usd_prices = _levels(["2024-01-02", "2024-01-04"], [100.0, 102.0])
    fx = _levels(["2024-01-02", "2024-01-03"], [1.35, 1.36])

    result = align_cad_valuations(
        usd_prices, "USD", _calendar("2024-01-02", "2024-01-03", "2024-01-04"), fx
    )

    assert result["valuation_date"].is_monotonic_increasing
    assert result["valuation_date"].is_unique
    assert (result["source_price_date"] <= result["valuation_date"]).all()
    assert (result["fx_source_date"] <= result["valuation_date"]).all()
    assert (result["cad_adjusted_value"] > 0).all()
    assert set(result["trading_currency"]) == {"USD"}
    assert set(result["valuation_calendar"]) == {VALUATION_CALENDAR_ID}
    assert result["price_age_days"].tolist() == [0, 1, 0]
    assert result["fx_age_days"].tolist() == [0, 0, 1]


def test_cash_accrues_over_actual_days_with_lagged_rate() -> None:
    """Cash uses ACT/365 and only the rate known at each interval start."""
    valuation_dates = _calendar("2024-05-17", "2024-05-21", "2024-05-22")
    rates = pd.DataFrame(
        {
            "rate_date": pd.to_datetime(["2024-05-16", "2024-05-21"]),
            "annualized_rate": [0.05, 0.01],
        }
    )
    observed = pd.DataFrame(columns=["price_date", "daily_return"])

    result = build_blended_cash_returns(valuation_dates, rates, observed)

    assert result["daily_return"].tolist() == pytest.approx(
        [0.05 * 4.0 / 365.0, 0.01 / 365.0]
    )


def test_duplicate_or_unsorted_valuation_dates_are_rejected() -> None:
    """Calendar ordering and uniqueness are governed inputs, not repairable noise."""
    prices = _levels(["2024-01-02", "2024-01-03"], [100.0, 101.0])

    with pytest.raises(ValueError, match="unique"):
        align_cad_valuations(
            prices, "CAD", _calendar("2024-01-02", "2024-01-02")
        )
    with pytest.raises(ValueError, match="sorted"):
        align_cad_valuations(
            prices, "CAD", _calendar("2024-01-03", "2024-01-02")
        )


class _StaggeredCalendarProvider:
    """Deterministic eight-asset provider with Canada/U.S. holiday mismatches."""

    def fetch(self, symbol: str, start_date: date, end_date: date) -> MarketData:
        del start_date, end_date
        if symbol == "CAD=X":
            dates = ["2024-06-28", "2024-07-02", "2024-07-03", "2024-07-04", "2024-07-05"]
            values = [1.0] * len(dates)
            currency = "CAD"
        elif symbol in {"VTI", "BND"}:
            dates = ["2024-06-28", "2024-07-01", "2024-07-02", "2024-07-03", "2024-07-05"]
            values = [100.0, 110.0, 121.0, 121.0, 133.1]
            currency = "USD"
        else:
            dates = ["2024-06-28", "2024-07-02", "2024-07-03", "2024-07-04", "2024-07-05"]
            values = [100.0, 101.0, 102.0, 103.0, 104.0]
            currency = "CAD"
        frame = _levels(dates, values).rename(columns={"adjusted_close": "raw_close"})
        frame["adjusted_close"] = values
        return MarketData(symbol=symbol, currency=currency, frame=frame)


def test_ingestion_persists_staggered_calendar_lineage_and_is_idempotent(
    tmp_path: Path,
) -> None:
    """The complete universe keeps holiday returns, causal lineage, and clean errors."""
    database_path = tmp_path / "staggered.duckdb"
    provider = _StaggeredCalendarProvider()

    first = ingest_market_data(
        database_path,
        provider,
        date(2024, 6, 28),
        date(2024, 7, 5),
        source_run_id="STAGGERED_1",
    )
    second = ingest_market_data(
        database_path,
        provider,
        date(2024, 6, 28),
        date(2024, 7, 5),
        source_run_id="STAGGERED_2",
    )

    with duckdb.connect(str(database_path), read_only=True) as connection:
        vti_returns = connection.execute(
            "SELECT return_date, daily_return FROM daily_returns "
            "WHERE asset_id = 'VTI' ORDER BY return_date"
        ).fetchall()
        carried = connection.execute(
            "SELECT source_price_date, price_age_days FROM asset_valuations "
            "WHERE asset_id = 'VTI' AND valuation_date = DATE '2024-07-04'"
        ).fetchone()
        error_count = connection.execute(
            "SELECT COUNT(*) FROM vw_data_quality_checks WHERE severity = 'ERROR'"
        ).fetchone()[0]

    assert first.valuation_rows_inserted == 40
    assert first.return_rows_inserted == 32
    assert second.valuation_rows_inserted == 0
    assert second.return_rows_inserted == 0
    assert [row[0] for row in vti_returns] == [
        date(2024, 7, 2),
        date(2024, 7, 3),
        date(2024, 7, 4),
        date(2024, 7, 5),
    ]
    assert [float(row[1]) for row in vti_returns] == pytest.approx([0.21, 0.0, 0.0, 0.10])
    assert carried == (date(2024, 7, 3), 1)
    assert error_count == 0
