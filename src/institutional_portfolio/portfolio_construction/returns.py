"""Governed DuckDB return-matrix extraction for portfolio estimation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

import duckdb
import pandas as pd

from institutional_portfolio.data_ingestion.pipeline import METHODOLOGY_VERSION

SampleMode = Literal["CORE", "ALL_OBSERVED"]


@dataclass(frozen=True)
class ReturnMatrix:
    """Canadian-valuation-calendar CAD return matrix and its diagnostics."""

    frame: pd.DataFrame
    asset_ids: tuple[str, ...]
    as_of_date: date
    sample_mode: SampleMode
    methodology_version: str
    source_rows: int
    common_observations: int
    incomplete_dates_dropped: int
    modeled_rows_excluded: int


def load_return_matrix(
    database_path: str | Path,
    asset_ids: tuple[str, ...],
    as_of_date: date,
    sample_mode: SampleMode = "CORE",
    methodology_version: str = METHODOLOGY_VERSION,
) -> ReturnMatrix:
    """Load governed CAD returns on the synchronized Canadian valuation calendar."""
    path = Path(database_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Database not found: {path}")
    if not asset_ids or len(asset_ids) != len(set(asset_ids)):
        raise ValueError("asset_ids must be non-empty and unique")
    if sample_mode not in ("CORE", "ALL_OBSERVED"):
        raise ValueError(f"Unsupported sample mode: {sample_mode}")
    if not methodology_version:
        raise ValueError("methodology_version must be non-empty")

    placeholders = ", ".join("?" for _ in asset_ids)
    query = (
        "SELECT asset_id, return_date, daily_return, reporting_currency, "
        "is_model_estimate FROM daily_returns "
        f"WHERE asset_id IN ({placeholders}) AND return_date <= ? "
        "AND methodology_version = ? ORDER BY return_date, asset_id"
    )
    parameters = [*asset_ids, as_of_date, methodology_version]
    with duckdb.connect(str(path), read_only=True) as connection:
        rows = connection.execute(query, parameters).fetchdf()
    if rows.empty:
        raise ValueError("No governed returns matched the requested sample")
    if rows.duplicated(subset=["asset_id", "return_date"]).any():
        raise ValueError("Governed returns contain duplicate asset/date observations")
    present_ids = {str(asset_id) for asset_id in rows["asset_id"].unique()}
    missing_ids = sorted(set(asset_ids) - present_ids)
    if missing_ids:
        raise ValueError(f"Governed returns are missing assets: {missing_ids}")
    currencies = {str(currency) for currency in rows["reporting_currency"].unique()}
    if currencies != {"CAD"}:
        raise ValueError(f"Expected only CAD governed returns, found {sorted(currencies)}")

    source_rows = len(rows)
    modeled_rows_excluded = 0
    if sample_mode == "ALL_OBSERVED":
        modeled_rows_excluded = int(rows["is_model_estimate"].sum())
        rows = rows.loc[~rows["is_model_estimate"]].copy()
    unique_dates = int(rows["return_date"].nunique())
    matrix = rows.pivot(index="return_date", columns="asset_id", values="daily_return")
    matrix = matrix.reindex(columns=list(asset_ids))
    complete = matrix.notna().all(axis="columns")
    if complete.any():
        first_complete_position = int(complete.to_numpy().argmax())
        interior_incomplete = ~complete.iloc[first_complete_position:]
        if interior_incomplete.any():
            missing_date = matrix.index[first_complete_position:][interior_incomplete][0]
            raise ValueError(
                "Governed synchronized returns contain an incomplete interior date: "
                f"{missing_date}"
            )
    matrix = matrix.loc[complete]
    matrix.index = pd.DatetimeIndex(matrix.index)
    matrix.columns.name = None
    matrix = matrix.astype(float)
    if matrix.empty:
        raise ValueError("No common complete return dates remain after alignment")
    if not matrix.index.is_monotonic_increasing or matrix.index.has_duplicates:
        raise ValueError("Aligned return dates must be sorted and unique")

    return ReturnMatrix(
        frame=matrix,
        asset_ids=asset_ids,
        as_of_date=as_of_date,
        sample_mode=sample_mode,
        methodology_version=methodology_version,
        source_rows=source_rows,
        common_observations=len(matrix),
        incomplete_dates_dropped=unique_dates - len(matrix),
        modeled_rows_excluded=modeled_rows_excluded,
    )
