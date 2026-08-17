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

METHODOLOGY_VERSION = "total_return_cad_v1"
USD_CAD_SYMBOL = "CAD=X"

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
    frame["price_date"] = pd.to_datetime(
        frame["price_date"], errors="raise", utc=True
    ).dt.tz_localize(None)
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


def calculate_cad_returns(
    prices: pd.DataFrame,
    trading_currency: str,
    fx_prices: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Calculate unhedged CAD total returns using backward-only FX alignment."""
    cad_values = prices.loc[:, ["price_date", "adjusted_close"]].copy()
    if trading_currency == "USD":
        if fx_prices is None:
            raise ValueError("USD assets require USD/CAD observations")
        fx = fx_prices.loc[:, ["price_date", "adjusted_close"]].rename(
            columns={"adjusted_close": "usd_cad"}
        )
        cad_values = pd.merge_asof(
            cad_values.sort_values("price_date"),
            fx.sort_values("price_date"),
            on="price_date",
            direction="backward",
            tolerance=pd.Timedelta(days=7),
        )
        if cad_values["usd_cad"].isna().any():
            missing_date = cad_values.loc[cad_values["usd_cad"].isna(), "price_date"].iloc[0]
            raise ValueError(f"No prior USD/CAD rate within 7 days of {missing_date.date()}")
        cad_values["cad_value"] = cad_values["adjusted_close"] * cad_values["usd_cad"]
    elif trading_currency == "CAD":
        cad_values["cad_value"] = cad_values["adjusted_close"]
    else:
        raise ValueError(f"Unsupported trading currency: {trading_currency}")

    cad_values["daily_return"] = cad_values["cad_value"].pct_change(fill_method=None)
    return cad_values.loc[cad_values["daily_return"].notna(), ["price_date", "daily_return"]]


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

    price_rows_inserted = 0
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
            returns = calculate_cad_returns(prices, asset.trading_currency, fx_prices)
            if asset.asset_id == "CBIL" and rates is not None:
                returns = build_blended_cash_returns(
                    normalized["XIC"]["price_date"], rates, returns
                )
            price_rows_inserted += _load_prices(connection, asset, prices, run_id)
            return_rows_inserted += _load_returns(connection, asset, returns, run_id)

    all_dates = pd.concat([frame["price_date"] for frame in normalized.values()])
    return IngestionSummary(
        source_run_id=run_id,
        price_rows_inserted=price_rows_inserted,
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
        return_source = str(record.get("return_source", "YAHOO_ADJUSTED"))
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
