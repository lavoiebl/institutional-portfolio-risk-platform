"""Modeled pre-inception cash returns and observed-CBIL blending."""

from __future__ import annotations

from datetime import date
from typing import cast

import pandas as pd

from institutional_portfolio.data_ingestion.models import RateData

MODEL_SOURCE = "BANK_OF_CANADA_V80691344_MODEL"
OBSERVED_SOURCE = "YAHOO_ADJUSTED_CBIL_CANADIAN_CALENDAR"


def validate_rate_data(
    rate_data: RateData,
    expected_series_id: str,
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    """Validate annualized decimal reference rates without filling missing dates."""
    if rate_data.series_id != expected_series_id:
        raise ValueError(
            f"Expected rate series {expected_series_id}, received {rate_data.series_id}"
        )
    required = {"rate_date", "annualized_rate"}
    missing = required - set(rate_data.frame.columns)
    if missing:
        raise ValueError(f"Rate series is missing columns: {sorted(missing)}")
    frame = rate_data.frame.loc[:, ["rate_date", "annualized_rate"]].copy()
    frame["rate_date"] = pd.to_datetime(
        frame["rate_date"], errors="raise", utc=True
    ).dt.tz_localize(None)
    frame["annualized_rate"] = pd.to_numeric(frame["annualized_rate"], errors="raise")
    if frame["annualized_rate"].isna().any() or (frame["annualized_rate"] <= -1).any():
        raise ValueError("Reference rates must be non-null decimal rates greater than -1")
    if frame["rate_date"].duplicated().any():
        raise ValueError("Reference-rate series contains duplicate dates")
    if (frame["rate_date"].dt.date < start_date).any() or (
        frame["rate_date"].dt.date > end_date
    ).any():
        raise ValueError("Reference-rate series contains dates outside the request interval")
    return frame.sort_values("rate_date", kind="stable").reset_index(drop=True)


def build_blended_cash_returns(
    reference_dates: pd.Series,
    annualized_rates: pd.DataFrame,
    observed_cbil_returns: pd.DataFrame,
) -> pd.DataFrame:
    """Blend modeled T-bill accruals before CBIL with observed returns thereafter.

    Each modeled interval uses only a yield published on or before the interval's
    starting date. Simple interest accrues over actual calendar days on a 365-day basis.
    """
    calendar = pd.DataFrame(
        {"price_date": pd.to_datetime(reference_dates).drop_duplicates().sort_values()}
    )
    calendar["accrual_start"] = calendar["price_date"].shift(1)
    modeled = calendar.loc[calendar["accrual_start"].notna()].copy()
    rates = annualized_rates.rename(columns={"rate_date": "published_date"})
    modeled = pd.merge_asof(
        modeled.sort_values("accrual_start"),
        rates.sort_values("published_date"),
        left_on="accrual_start",
        right_on="published_date",
        direction="backward",
        tolerance=pd.Timedelta(days=14),
    )
    if modeled["annualized_rate"].isna().any():
        missing_date = modeled.loc[modeled["annualized_rate"].isna(), "accrual_start"].iloc[0]
        raise ValueError(f"No prior T-bill yield within 14 days of {missing_date.date()}")
    day_count = (modeled["price_date"] - modeled["accrual_start"]).dt.days
    modeled["daily_return"] = modeled["annualized_rate"] * day_count / 365.0
    modeled["return_source"] = MODEL_SOURCE
    modeled["is_model_estimate"] = True

    observed = observed_cbil_returns.copy()
    observed["price_date"] = pd.to_datetime(observed["price_date"])
    observed["return_source"] = OBSERVED_SOURCE
    observed["is_model_estimate"] = False
    if observed.empty:
        return modeled.loc[:, ["price_date", "daily_return", "return_source", "is_model_estimate"]]

    first_observed_date = observed["price_date"].min()
    modeled = modeled.loc[modeled["price_date"] < first_observed_date]
    blended = pd.concat(
        [
            modeled.loc[:, ["price_date", "daily_return", "return_source", "is_model_estimate"]],
            observed.loc[:, ["price_date", "daily_return", "return_source", "is_model_estimate"]],
        ],
        ignore_index=True,
    )
    if blended["price_date"].duplicated().any():
        raise ValueError("Blended cash returns contain duplicate dates")
    return cast(
        pd.DataFrame,
        blended.sort_values("price_date", kind="stable").reset_index(drop=True),
    )
