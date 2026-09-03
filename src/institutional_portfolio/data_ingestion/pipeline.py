"""Validated market-data ingestion, CAD conversion, and DuckDB loading."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import duckdb
import pandas as pd

from institutional_portfolio.data_ingestion.cash_proxy import (
    build_blended_cash_returns,
    validate_rate_data,
)
from institutional_portfolio.data_ingestion.models import (
    AssetSpec,
    IngestionSummary,
    MarketData,
)
from institutional_portfolio.data_ingestion.provider import MarketDataProvider
from institutional_portfolio.data_ingestion.rates import TBILL_SERIES_ID, RateDataProvider
from institutional_portfolio.database import build_database

METHODOLOGY_VERSION = "total_return_cad_canadian_calendar_v2"
USD_CAD_SYMBOL = "CAD=X"
VALUATION_CALENDAR_ID = "XIC_OBSERVED_CANADIAN_SESSIONS"
MAXIMUM_PRICE_AGE_DAYS = 7
MAXIMUM_FX_AGE_DAYS = 7
OBSERVED_RETURN_SOURCE = "YAHOO_ADJUSTED_CANADIAN_CALENDAR"

ASSET_UNIVERSE = (
    AssetSpec(
        "XIC",
        "XIC.TO",
        "iShares Core S&P/TSX Capped Composite ETF",
        "CA_EQ",
        "Canadian Equity",
        "CAD",
    ),
    AssetSpec("VTI", "VTI", "Vanguard Total Stock Market ETF", "US_EQ", "U.S. Equity", "USD"),
    AssetSpec(
        "XEF",
        "XEF.TO",
        "iShares Core MSCI EAFE IMI ETF",
        "INTL_EQ",
        "International Equity",
        "CAD",
    ),
    AssetSpec("ZAG", "ZAG.TO", "BMO Aggregate Bond Index ETF", "CA_BOND", "Canadian Bonds", "CAD"),
    AssetSpec(
        "BND",
        "BND",
        "Vanguard Total Bond Market ETF",
        "GLOBAL_BOND",
        "Global/U.S. Bonds",
        "USD",
    ),
    AssetSpec("CGL", "CGL.TO", "iShares Gold Bullion ETF", "GOLD", "Gold", "CAD"),
    AssetSpec(
        "XRE",
        "XRE.TO",
        "iShares S&P/TSX Capped REIT ETF",
        "REAL_ESTATE",
        "Real Estate",
        "CAD",
    ),
    AssetSpec("CBIL", "CBIL.TO", "Global X 0-3 Month T-Bill ETF", "CASH", "Cash / T-Bills", "CAD"),
)


def validate_market_data(
    market_data: MarketData,
    expected_symbol: str,
    expected_currency: str,
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    """Validate and return sorted normalized observations without silent repairs."""
    if market_data.symbol != expected_symbol:
        raise ValueError(f"Expected symbol {expected_symbol}, received {market_data.symbol}")
    if market_data.currency != expected_currency:
        raise ValueError(
            f"Expected {expected_currency} currency for {expected_symbol}, "
            f"received {market_data.currency or 'missing currency'}"
        )
    required = {"price_date", "raw_close", "adjusted_close"}
    missing = required - set(market_data.frame.columns)
    if missing:
        raise ValueError(f"{expected_symbol} is missing columns: {sorted(missing)}")

    frame = market_data.frame.loc[:, ["price_date", "raw_close", "adjusted_close"]].copy()
    # Provider timestamps label a market trading date. Preserve that local date instead of
    # shifting midnight bars to a UTC instant, which can corrupt calendar-day age calculations.
    provider_dates = [pd.Timestamp(value).date() for value in frame["price_date"]]
    frame["price_date"] = pd.to_datetime(provider_dates, errors="raise")
    for column in ("raw_close", "adjusted_close"):
        frame[column] = pd.to_numeric(frame[column], errors="raise")
        if frame[column].isna().any() or (frame[column] <= 0).any():
            raise ValueError(f"{expected_symbol} contains missing or non-positive {column}")
    if frame["price_date"].duplicated().any():
        raise ValueError(f"{expected_symbol} contains duplicate dates")
    if (frame["price_date"].dt.date < start_date).any() or (
        frame["price_date"].dt.date > end_date
    ).any():
        raise ValueError(f"{expected_symbol} contains observations outside the request interval")
    return frame.sort_values("price_date", kind="stable").reset_index(drop=True)


def build_canadian_valuation_calendar(
    normalized_prices: dict[str, pd.DataFrame],
) -> pd.Series:
    """Build and cross-check the governed Canadian valuation calendar.

    XIC is the broad Canadian-market reference. Observed dates from the other
    Canadian-listed proxies must be a subset of the XIC dates, preventing a
    missing XIC bar from silently deleting an otherwise observed Canadian session.
    """
    if "XIC" not in normalized_prices:
        raise ValueError("XIC prices are required for the Canadian valuation calendar")
    reference = pd.DatetimeIndex(
        pd.to_datetime(normalized_prices["XIC"]["price_date"], errors="raise")
    ).drop_duplicates().sort_values()
    if reference.empty:
        raise ValueError("XIC valuation calendar must be non-empty")

    for asset in ASSET_UNIVERSE:
        if asset.trading_currency != "CAD" or asset.asset_id == "XIC":
            continue
        if asset.asset_id not in normalized_prices:
            raise ValueError(
                f"{asset.asset_id} prices are required to validate the Canadian calendar"
            )
        observed = pd.DatetimeIndex(
            pd.to_datetime(normalized_prices[asset.asset_id]["price_date"], errors="raise")
        ).drop_duplicates()
        unexpected = observed.difference(reference)
        if not unexpected.empty:
            first = unexpected.min().date()
            raise ValueError(
                f"XIC reference calendar is missing Canadian session {first} "
                f"observed for {asset.asset_id}"
            )

    usd_assets = [asset for asset in ASSET_UNIVERSE if asset.trading_currency == "USD"]
    if len(usd_assets) > 1:
        reference_us_asset = usd_assets[0]
        reference_us_dates = pd.DatetimeIndex(
            pd.to_datetime(
                normalized_prices[reference_us_asset.asset_id]["price_date"], errors="raise"
            )
        ).drop_duplicates()
        for asset in usd_assets[1:]:
            observed_us_dates = pd.DatetimeIndex(
                pd.to_datetime(normalized_prices[asset.asset_id]["price_date"], errors="raise")
            ).drop_duplicates()
            shared_history_start = max(reference_us_dates.min(), observed_us_dates.min())
            shared_history_end = min(reference_us_dates.max(), observed_us_dates.max())
            relevant_valuations = reference[
                (reference >= shared_history_start) & (reference <= shared_history_end)
            ]
            reference_open = relevant_valuations.intersection(reference_us_dates)
            observed_open = relevant_valuations.intersection(observed_us_dates)
            inconsistent = reference_open.symmetric_difference(observed_open)
            if not inconsistent.empty:
                first = inconsistent.min().date()
                raise ValueError(
                    f"Inconsistent U.S.-market price coverage on Canadian valuation date "
                    f"{first}: {reference_us_asset.asset_id} and {asset.asset_id} disagree"
                )
    return pd.Series(reference, name="valuation_date")


def align_cad_valuations(
    prices: pd.DataFrame,
    trading_currency: str,
    valuation_dates: pd.Series | pd.DatetimeIndex,
    fx_prices: pd.DataFrame | None = None,
    *,
    allow_leading_missing: bool = True,
    maximum_price_age_days: int = MAXIMUM_PRICE_AGE_DAYS,
    maximum_fx_age_days: int = MAXIMUM_FX_AGE_DAYS,
) -> pd.DataFrame:
    """Causally align adjusted price and FX levels to Canadian valuation dates."""
    if maximum_price_age_days < 0 or maximum_fx_age_days < 0:
        raise ValueError("Valuation staleness limits must be non-negative")
    calendar_index = pd.DatetimeIndex(pd.to_datetime(valuation_dates, errors="raise"))
    if calendar_index.empty or calendar_index.has_duplicates:
        raise ValueError("Valuation dates must be non-empty and unique")
    if not calendar_index.is_monotonic_increasing:
        raise ValueError("Valuation dates must be sorted")

    source = prices.loc[:, ["price_date", "adjusted_close"]].copy()
    source["price_date"] = pd.to_datetime(source["price_date"], errors="raise")
    source["adjusted_close"] = pd.to_numeric(source["adjusted_close"], errors="raise")
    if source["price_date"].duplicated().any():
        raise ValueError("Price levels contain duplicate dates")
    if source["adjusted_close"].isna().any() or (source["adjusted_close"] <= 0).any():
        raise ValueError("Adjusted price levels must be positive and non-null")
    source = source.sort_values("price_date", kind="stable").rename(
        columns={"price_date": "source_price_date", "adjusted_close": "local_adjusted_close"}
    )
    calendar = pd.DataFrame({"valuation_date": calendar_index})
    aligned = pd.merge_asof(
        calendar,
        source,
        left_on="valuation_date",
        right_on="source_price_date",
        direction="backward",
    )
    leading = aligned["source_price_date"].isna()
    if leading.any() and not allow_leading_missing:
        missing = aligned.loc[leading, "valuation_date"].iloc[0]
        raise ValueError(f"No prior adjusted price available for valuation date {missing.date()}")
    aligned = aligned.loc[~leading].copy()
    if aligned.empty:
        raise ValueError("No causal price levels overlap the valuation calendar")
    aligned["price_age_days"] = (
        aligned["valuation_date"] - aligned["source_price_date"]
    ).dt.days
    stale_price = aligned["price_age_days"] > maximum_price_age_days
    if stale_price.any():
        missing = aligned.loc[stale_price, "valuation_date"].iloc[0]
        raise ValueError(f"No prior adjusted price within tolerance of {missing.date()}")
    if trading_currency == "CAD" and (aligned["price_age_days"] != 0).any():
        missing = aligned.loc[aligned["price_age_days"] != 0, "valuation_date"].iloc[0]
        raise ValueError(f"Missing Canadian-listed price on valuation date {missing.date()}")

    if trading_currency == "USD":
        if fx_prices is None:
            raise ValueError("USD assets require USD/CAD observations")
        fx = fx_prices.loc[:, ["price_date", "adjusted_close"]].copy()
        fx["price_date"] = pd.to_datetime(fx["price_date"], errors="raise")
        fx["adjusted_close"] = pd.to_numeric(fx["adjusted_close"], errors="raise")
        if fx["price_date"].duplicated().any():
            raise ValueError("USD/CAD levels contain duplicate dates")
        if fx["adjusted_close"].isna().any() or (fx["adjusted_close"] <= 0).any():
            raise ValueError("USD/CAD levels must be positive and non-null")
        fx = fx.sort_values("price_date", kind="stable").rename(
            columns={"price_date": "fx_source_date", "adjusted_close": "usd_cad"}
        )
        aligned = pd.merge_asof(
            aligned.sort_values("valuation_date"),
            fx,
            left_on="valuation_date",
            right_on="fx_source_date",
            direction="backward",
        )
        if aligned["usd_cad"].isna().any():
            missing = aligned.loc[aligned["usd_cad"].isna(), "valuation_date"].iloc[0]
            raise ValueError(f"No prior USD/CAD level for valuation date {missing.date()}")
        aligned["fx_age_days"] = (
            aligned["valuation_date"] - aligned["fx_source_date"]
        ).dt.days
        stale_fx = aligned["fx_age_days"] > maximum_fx_age_days
        if stale_fx.any():
            missing = aligned.loc[stale_fx, "valuation_date"].iloc[0]
            raise ValueError(f"No prior USD/CAD level within tolerance of {missing.date()}")
        aligned["cad_adjusted_value"] = (
            aligned["local_adjusted_close"] * aligned["usd_cad"]
        )
    elif trading_currency == "CAD":
        aligned["fx_source_date"] = pd.NaT
        aligned["usd_cad"] = float("nan")
        aligned["fx_age_days"] = pd.array([pd.NA] * len(aligned), dtype="Int64")
        aligned["cad_adjusted_value"] = aligned["local_adjusted_close"]
    else:
        raise ValueError(f"Unsupported trading currency: {trading_currency}")

    aligned["trading_currency"] = trading_currency
    aligned["valuation_calendar"] = VALUATION_CALENDAR_ID
    columns = [
        "valuation_date",
        "source_price_date",
        "local_adjusted_close",
        "trading_currency",
        "price_age_days",
        "fx_source_date",
        "usd_cad",
        "fx_age_days",
        "cad_adjusted_value",
        "valuation_calendar",
    ]
    return aligned.loc[:, columns].reset_index(drop=True)


def calculate_cad_returns(valuations: pd.DataFrame) -> pd.DataFrame:
    """Calculate CAD returns only after causal level alignment."""
    required = {"valuation_date", "cad_adjusted_value"}
    missing = required - set(valuations.columns)
    if missing:
        raise ValueError(f"Aligned valuations are missing columns: {sorted(missing)}")
    aligned = valuations.loc[:, ["valuation_date", "cad_adjusted_value"]].copy()
    aligned["valuation_date"] = pd.to_datetime(aligned["valuation_date"], errors="raise")
    aligned["cad_adjusted_value"] = pd.to_numeric(
        aligned["cad_adjusted_value"], errors="raise"
    )
    if aligned.empty or aligned["valuation_date"].duplicated().any():
        raise ValueError("Aligned valuations must be non-empty and unique")
    if not aligned["valuation_date"].is_monotonic_increasing:
        raise ValueError("Aligned valuation dates must be sorted")
    if aligned["cad_adjusted_value"].isna().any() or (
        aligned["cad_adjusted_value"] <= 0
    ).any():
        raise ValueError("Aligned CAD valuation levels must be positive and non-null")

    aligned["daily_return"] = aligned["cad_adjusted_value"].pct_change(fill_method=None)
    result = aligned.loc[
        aligned["daily_return"].notna(), ["valuation_date", "daily_return"]
    ].rename(columns={"valuation_date": "price_date"})
    result["return_source"] = OBSERVED_RETURN_SOURCE
    result["is_model_estimate"] = False
    return result.reset_index(drop=True)


def ingest_market_data(
    database_path: str | Path,
    provider: MarketDataProvider,
    start_date: date,
    end_date: date,
    source_run_id: str | None = None,
    rate_provider: RateDataProvider | None = None,
) -> IngestionSummary:
    """Fetch, validate, convert, and idempotently load the governed universe."""
    if start_date >= end_date:
        raise ValueError("start_date must be earlier than end_date")
    run_id = source_run_id or datetime.now(UTC).strftime("yf_%Y%m%dT%H%M%SZ")
    output_path = Path(database_path).expanduser().resolve()
    if not output_path.exists():
        build_database(output_path)

    normalized: dict[str, pd.DataFrame] = {}
    for asset in ASSET_UNIVERSE:
        result = provider.fetch(asset.ticker, start_date, end_date)
        normalized[asset.asset_id] = validate_market_data(
            result, asset.ticker, asset.trading_currency, start_date, end_date
        )

    fx_prices: pd.DataFrame | None = None
    if any(asset.trading_currency == "USD" for asset in ASSET_UNIVERSE):
        fx_result = provider.fetch(USD_CAD_SYMBOL, start_date, end_date)
        fx_prices = validate_market_data(fx_result, USD_CAD_SYMBOL, "CAD", start_date, end_date)

    valuation_dates = build_canadian_valuation_calendar(normalized)
    price_rows_inserted = 0
    valuation_rows_inserted = 0
    return_rows_inserted = 0
    reference_rate_rows_inserted = 0
    rates: pd.DataFrame | None = None
    if rate_provider is not None:
        rate_start = start_date - timedelta(days=14)
        rate_result = rate_provider.fetch(TBILL_SERIES_ID, rate_start, end_date)
        rates = validate_rate_data(rate_result, TBILL_SERIES_ID, rate_start, end_date)

    with duckdb.connect(str(output_path)) as connection:
        _load_metadata(connection)
        if rates is not None:
            reference_rate_rows_inserted = _load_reference_rates(connection, rates, run_id)
        for asset in ASSET_UNIVERSE:
            prices = normalized[asset.asset_id]
            valuations = align_cad_valuations(
                prices,
                asset.trading_currency,
                valuation_dates,
                fx_prices,
                allow_leading_missing=True,
            )
            returns = calculate_cad_returns(valuations)
            if asset.asset_id == "CBIL" and rates is not None:
                returns = build_blended_cash_returns(valuation_dates, rates, returns)
            price_rows_inserted += _load_prices(connection, asset, prices, run_id)
            valuation_rows_inserted += _load_valuations(
                connection, asset, valuations, run_id
            )
            return_rows_inserted += _load_returns(connection, asset, returns, run_id)

    all_dates = pd.concat([frame["price_date"] for frame in normalized.values()])
    return IngestionSummary(
        source_run_id=run_id,
        price_rows_inserted=price_rows_inserted,
        valuation_rows_inserted=valuation_rows_inserted,
        return_rows_inserted=return_rows_inserted,
        reference_rate_rows_inserted=reference_rate_rows_inserted,
        assets_loaded=len(ASSET_UNIVERSE),
        first_date=str(all_dates.min().date()),
        last_date=str(all_dates.max().date()),
    )


def _load_metadata(connection: duckdb.DuckDBPyConnection) -> None:
    for asset in ASSET_UNIVERSE:
        connection.execute(
            "INSERT INTO asset_classes (asset_class_id, name) VALUES (?, ?) ON CONFLICT DO NOTHING",
            [asset.asset_class_id, asset.asset_class_name],
        )
        connection.execute(
            "INSERT INTO assets "
            "(asset_id, ticker, asset_name, asset_class_id, trading_currency, provider, "
            "provider_symbol) VALUES (?, ?, ?, ?, ?, 'YAHOO_FINANCE', ?) "
            "ON CONFLICT DO NOTHING",
            [
                asset.asset_id,
                asset.ticker,
                asset.asset_name,
                asset.asset_class_id,
                asset.trading_currency,
                asset.ticker,
            ],
        )


def _load_prices(
    connection: duckdb.DuckDBPyConnection,
    asset: AssetSpec,
    prices: pd.DataFrame,
    run_id: str,
) -> int:
    existing = {
        str(row[0]): (float(row[1]) if row[1] is not None else None, float(row[2]), str(row[3]))
        for row in connection.execute(
            "SELECT price_date, raw_close, adjusted_close, currency FROM prices WHERE asset_id = ?",
            [asset.asset_id],
        ).fetchall()
    }
    rows: list[tuple[object, ...]] = []
    for record in prices.to_dict(orient="records"):
        price_date = pd.Timestamp(record["price_date"]).date()
        key = str(price_date)
        raw_close = float(record["raw_close"])
        adjusted_close = float(record["adjusted_close"])
        candidate = (raw_close, adjusted_close, asset.trading_currency)
        if key in existing:
            stored = existing[key]
            values_differ = stored[0] is None or abs(stored[0] - raw_close) > 1e-8
            values_differ = values_differ or abs(stored[1] - adjusted_close) > 1e-8
            if values_differ or stored[2] != candidate[2]:
                raise ValueError(f"Provider revision detected for {asset.ticker} on {key}")
            continue
        rows.append(
            (
                asset.asset_id,
                price_date,
                raw_close,
                adjusted_close,
                asset.trading_currency,
                run_id,
            )
        )
    if rows:
        connection.executemany(
            "INSERT INTO prices "
            "(asset_id, price_date, raw_close, adjusted_close, currency, source_run_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)


def _load_valuations(
    connection: duckdb.DuckDBPyConnection,
    asset: AssetSpec,
    valuations: pd.DataFrame,
    run_id: str,
) -> int:
    existing = {
        str(row[0]): tuple(row[1:])
        for row in connection.execute(
            "SELECT valuation_date, source_price_date, local_adjusted_close, "
            "trading_currency, price_age_days, fx_source_date, usd_cad, fx_age_days, "
            "cad_adjusted_value, valuation_calendar FROM asset_valuations "
            "WHERE asset_id = ? AND methodology_version = ?",
            [asset.asset_id, METHODOLOGY_VERSION],
        ).fetchall()
    }
    rows: list[tuple[object, ...]] = []
    for record in valuations.to_dict(orient="records"):
        valuation_date = pd.Timestamp(record["valuation_date"]).date()
        source_price_date = pd.Timestamp(record["source_price_date"]).date()
        fx_source_date = (
            None
            if pd.isna(record["fx_source_date"])
            else pd.Timestamp(record["fx_source_date"]).date()
        )
        usd_cad = None if pd.isna(record["usd_cad"]) else float(record["usd_cad"])
        fx_age_days = (
            None if pd.isna(record["fx_age_days"]) else int(record["fx_age_days"])
        )
        candidate = (
            source_price_date,
            float(record["local_adjusted_close"]),
            asset.trading_currency,
            int(record["price_age_days"]),
            fx_source_date,
            usd_cad,
            fx_age_days,
            float(record["cad_adjusted_value"]),
            str(record["valuation_calendar"]),
        )
        stored = existing.get(str(valuation_date))
        if stored is not None:
            exact_indexes = (0, 2, 3, 4, 6, 8)
            exact_matches = all(stored[index] == candidate[index] for index in exact_indexes)
            numeric_matches = abs(float(stored[1]) - candidate[1]) <= 1e-8
            numeric_matches = numeric_matches and abs(float(stored[7]) - candidate[7]) <= 1e-8
            if stored[5] is None or candidate[5] is None:
                numeric_matches = numeric_matches and stored[5] is None and candidate[5] is None
            else:
                numeric_matches = numeric_matches and abs(float(stored[5]) - candidate[5]) <= 1e-10
            if not exact_matches or not numeric_matches:
                raise ValueError(
                    f"Valuation revision detected for {asset.ticker} on {valuation_date}"
                )
            continue
        rows.append(
            (
                asset.asset_id,
                valuation_date,
                *candidate,
                METHODOLOGY_VERSION,
                run_id,
            )
        )
    if rows:
        connection.executemany(
            "INSERT INTO asset_valuations "
            "(asset_id, valuation_date, source_price_date, local_adjusted_close, "
            "trading_currency, price_age_days, fx_source_date, usd_cad, fx_age_days, "
            "cad_adjusted_value, valuation_calendar, methodology_version, source_run_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)


def _load_returns(
    connection: duckdb.DuckDBPyConnection,
    asset: AssetSpec,
    returns: pd.DataFrame,
    run_id: str,
) -> int:
    existing = {
        str(row[0]): (float(row[1]), str(row[2]), bool(row[3]))
        for row in connection.execute(
            "SELECT return_date, daily_return, return_source, is_model_estimate "
            "FROM daily_returns "
            "WHERE asset_id = ? AND methodology_version = ?",
            [asset.asset_id, METHODOLOGY_VERSION],
        ).fetchall()
    }
    rows: list[tuple[object, ...]] = []
    for record in returns.to_dict(orient="records"):
        return_date = pd.Timestamp(record["price_date"]).date()
        key = str(return_date)
        value = float(record["daily_return"])
        return_source = str(record.get("return_source", OBSERVED_RETURN_SOURCE))
        is_model_estimate = bool(record.get("is_model_estimate", False))
        if key in existing:
            stored_value, stored_source, stored_model_flag = existing[key]
            if (
                abs(stored_value - value) > 1e-10
                or stored_source != return_source
                or stored_model_flag != is_model_estimate
            ):
                raise ValueError(f"Return revision detected for {asset.ticker} on {key}")
            continue
        rows.append(
            (
                asset.asset_id,
                return_date,
                value,
                "CAD",
                return_source,
                is_model_estimate,
                METHODOLOGY_VERSION,
                run_id,
            )
        )
    if rows:
        connection.executemany(
            "INSERT INTO daily_returns "
            "(asset_id, return_date, daily_return, reporting_currency, return_source, "
            "is_model_estimate, methodology_version, source_run_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)


def _load_reference_rates(
    connection: duckdb.DuckDBPyConnection,
    rates: pd.DataFrame,
    run_id: str,
) -> int:
    existing = {
        str(row[0]): float(row[1])
        for row in connection.execute(
            "SELECT rate_date, annualized_rate FROM reference_rates WHERE series_id = ?",
            [TBILL_SERIES_ID],
        ).fetchall()
    }
    rows: list[tuple[object, ...]] = []
    for record in rates.to_dict(orient="records"):
        rate_date = pd.Timestamp(record["rate_date"]).date()
        key = str(rate_date)
        value = float(record["annualized_rate"])
        if key in existing:
            if abs(existing[key] - value) > 1e-10:
                raise ValueError(f"Reference-rate revision detected for {TBILL_SERIES_ID} on {key}")
            continue
        rows.append((TBILL_SERIES_ID, rate_date, value, "DECIMAL", "BANK_OF_CANADA", run_id))
    if rows:
        connection.executemany(
            "INSERT INTO reference_rates "
            "(series_id, rate_date, annualized_rate, rate_unit, provider, source_run_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)
