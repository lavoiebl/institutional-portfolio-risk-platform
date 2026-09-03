"""Governed generation and persistence of rebalance recommendations."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from institutional_portfolio.database import resolve_database_path
from institutional_portfolio.portfolio_construction.definitions import CORE_STATIC_PORTFOLIOS
from institutional_portfolio.portfolio_construction.optimization import (
    TRADING_DAYS_PER_YEAR,
    CovarianceConfig,
    estimate_covariance_as_of,
)
from institutional_portfolio.portfolio_construction.returns import load_return_matrix
from institutional_portfolio.rebalancing.definitions import (
    DRIFT_METHOD,
    DRIFT_OBSERVATIONS,
    METHODOLOGY_VERSION,
    RESULT_TYPE,
    RULE_VERSION,
    SNAPSHOT_TYPE,
    build_rebalance_rules,
)
from institutional_portfolio.rebalancing.engine import (
    calculate_drifted_weights,
    portfolio_volatility,
    recommend_rebalance,
)
from institutional_portfolio.rebalancing.models import RebalanceResult, RebalanceRule

COVARIANCE_LOOKBACK = 504
COVARIANCE_SHRINKAGE = 0.25


@dataclass(frozen=True)
class RebalanceLoadSummary:
    """Inserted rows and recommendation counts from one governed run."""

    rule_rows_inserted: int
    run_rows_inserted: int
    trade_rows_inserted: int
    portfolios_processed: int
    rebalance_recommendations: int
    as_of_date: date
    methodology_version: str


def generate_rebalance_recommendations(
    database_path: str | Path, as_of_date: date
) -> RebalanceLoadSummary:
    """Generate annual no-trade drift snapshots and any-breach/full-reset proposals."""
    path = resolve_database_path(database_path)
    asset_ids = tuple(allocation.asset_id for allocation in CORE_STATIC_PORTFOLIOS[1].allocations)
    returns = load_return_matrix(path, asset_ids, as_of_date, sample_mode="CORE")
    if len(returns.frame) < DRIFT_OBSERVATIONS:
        raise ValueError(f"At least {DRIFT_OBSERVATIONS} common returns are required")
    asset_classes = _load_asset_classes(path, asset_ids)
    covariance = estimate_covariance_as_of(
        returns.frame,
        asset_ids,
        as_of_date,
        CovarianceConfig(
            lookback_observations=COVARIANCE_LOOKBACK,
            diagonal_shrinkage=COVARIANCE_SHRINKAGE,
            annualization_factor=TRADING_DAYS_PER_YEAR,
        ),
    )
    rules_inserted = 0
    runs_inserted = 0
    trades_inserted = 0
    recommendations = 0
    portfolios_processed = 0
    with duckdb.connect(str(path)) as connection:
        connection.execute("BEGIN TRANSACTION")
        try:
            for spec in CORE_STATIC_PORTFOLIOS:
                targets = {asset_id: 0.0 for asset_id in asset_ids}
                targets.update(
                    {
                        allocation.asset_id: float(allocation.weight)
                        for allocation in spec.allocations
                    }
                )
                rules = build_rebalance_rules(targets, asset_classes)
                rules_inserted += _load_rules(connection, spec.portfolio_id, rules)
                drift_window = _select_drift_window(returns.frame, spec.effective_date)
                if drift_window is None:
                    continue
                drift_returns, assumed_reset_date = drift_window
                current = calculate_drifted_weights(drift_returns, targets)
                result = recommend_rebalance(current, rules)
                post_weights = (
                    targets if result.recommendation == "REBALANCE_TO_TARGET" else current
                )
                pre_volatility = portfolio_volatility(covariance.matrix, current, asset_ids)
                post_volatility = portfolio_volatility(covariance.matrix, post_weights, asset_ids)
                run_id = f"RB_{spec.portfolio_id}_{as_of_date:%Y%m%d}_{METHODOLOGY_VERSION}"
                runs_inserted += _load_run(
                    connection,
                    run_id,
                    spec.portfolio_id,
                    as_of_date,
                    assumed_reset_date,
                    drift_returns.index[0].date(),
                    len(drift_returns),
                    spec.effective_date,
                    returns.methodology_version,
                    covariance.config.lookback_observations,
                    covariance.config.diagonal_shrinkage,
                    covariance.config.annualization_factor,
                    pre_volatility,
                    post_volatility,
                    result,
                )
                trades_inserted += _load_trades(connection, run_id, spec.portfolio_id, result)
                recommendations += int(result.recommendation == "REBALANCE_TO_TARGET")
                portfolios_processed += 1
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise
    return RebalanceLoadSummary(
        rule_rows_inserted=rules_inserted,
        run_rows_inserted=runs_inserted,
        trade_rows_inserted=trades_inserted,
        portfolios_processed=portfolios_processed,
        rebalance_recommendations=recommendations,
        as_of_date=covariance.last_observation,
        methodology_version=METHODOLOGY_VERSION,
    )


def _select_drift_window(
    returns: pd.DataFrame, effective_date: date
) -> tuple[pd.DataFrame, date] | None:
    """Select the governed monitoring window and its assumed full-reset date."""
    post_effective = returns.loc[returns.index > pd.Timestamp(effective_date)]
    if post_effective.empty:
        return None
    drift_returns = post_effective.tail(DRIFT_OBSERVATIONS)
    assumed_reset_date = (
        post_effective.index[-DRIFT_OBSERVATIONS - 1].date()
        if len(post_effective) > DRIFT_OBSERVATIONS
        else effective_date
    )
    return drift_returns, assumed_reset_date


def _load_asset_classes(path: Path, asset_ids: tuple[str, ...]) -> dict[str, str]:
    placeholders = ", ".join("?" for _ in asset_ids)
    with duckdb.connect(str(path), read_only=True) as connection:
        rows = connection.execute(
            f"SELECT asset_id, asset_class_id FROM assets WHERE asset_id IN ({placeholders})",
            list(asset_ids),
        ).fetchall()
    mapping = {str(asset_id): str(asset_class_id) for asset_id, asset_class_id in rows}
    if set(mapping) != set(asset_ids):
        raise ValueError("Governed asset-class mappings are incomplete")
    return mapping


def _load_rules(
    connection: duckdb.DuckDBPyConnection,
    portfolio_id: str,
    rules: tuple[RebalanceRule, ...],
) -> int:
    existing = {
        str(row[0]): tuple(row[1:])
        for row in connection.execute(
            "SELECT asset_id, target_weight, lower_band, upper_band, cost_bps, "
            "methodology_version FROM rebalance_rules WHERE portfolio_id = ? "
            "AND rule_version = ?",
            [portfolio_id, RULE_VERSION],
        ).fetchall()
    }
    rows: list[tuple[object, ...]] = []
    for rule in rules:
        candidate = (
            rule.target_weight,
            rule.lower_band,
            rule.upper_band,
            rule.cost_bps,
            METHODOLOGY_VERSION,
        )
        stored = existing.get(rule.asset_id)
        if stored is not None:
            if (
                not all(
                    abs(float(stored[index]) - float(candidate[index])) <= 1e-10
                    for index in range(4)
                )
                or str(stored[4]) != METHODOLOGY_VERSION
            ):
                raise ValueError(
                    f"Rebalance rule revision conflict for {portfolio_id}/{rule.asset_id}"
                )
            continue
        rows.append((portfolio_id, RULE_VERSION, rule.asset_id, *candidate))
    if rows:
        connection.executemany(
            "INSERT INTO rebalance_rules (portfolio_id, rule_version, asset_id, "
            "target_weight, lower_band, upper_band, cost_bps, methodology_version) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)


def _load_run(
    connection: duckdb.DuckDBPyConnection,
    run_id: str,
    portfolio_id: str,
    as_of_date: date,
    assumed_reset_date: date,
    drift_start: date,
    drift_observation_count: int,
    weight_as_of_date: date,
    source_methodology: str,
    covariance_lookback: int,
    covariance_shrinkage: float,
    annualization_factor: int,
    pre_volatility: float,
    post_volatility: float,
    result: RebalanceResult,
) -> int:
    candidate = (
        portfolio_id,
        as_of_date,
        RULE_VERSION,
        "PROPOSED",
        result.recommendation,
        assumed_reset_date,
        drift_start,
        drift_observation_count,
        SNAPSHOT_TYPE,
        "CORE",
        RESULT_TYPE,
        weight_as_of_date,
        source_methodology,
        DRIFT_METHOD,
        result.breach_count,
        result.turnover,
        result.estimated_cost,
        pre_volatility,
        post_volatility,
        covariance_lookback,
        covariance_shrinkage,
        annualization_factor,
        "CAD",
        METHODOLOGY_VERSION,
    )
    existing = connection.execute(
        "SELECT portfolio_id, as_of_date, rule_version, status, recommendation, "
        "assumed_reset_date, drift_return_start_date, drift_observation_count, "
        "snapshot_type, sample_mode, "
        "result_type, weight_as_of_date, source_methodology_version, drift_method, "
        "breach_count, turnover, estimated_cost, pre_trade_volatility, "
        "post_trade_volatility, covariance_lookback, covariance_shrinkage, "
        "annualization_factor, reporting_currency, methodology_version "
        "FROM rebalance_runs WHERE rebalance_run_id = ?",
        [run_id],
    ).fetchone()
    if existing is not None:
        numeric_indexes = {7, 14, 15, 16, 17, 18, 19, 20, 21}
        matches = all(
            abs(float(existing[index]) - float(str(candidate[index]))) <= 1e-10
            if index in numeric_indexes
            else existing[index] == candidate[index]
            for index in range(len(candidate))
        )
        if not matches:
            raise ValueError(f"Rebalance run revision conflict for {run_id}")
        return 0
    connection.execute(
        "INSERT INTO rebalance_runs (rebalance_run_id, portfolio_id, as_of_date, "
        "rule_version, status, recommendation, assumed_reset_date, drift_return_start_date, "
        "drift_observation_count, snapshot_type, sample_mode, result_type, "
        "weight_as_of_date, source_methodology_version, drift_method, breach_count, "
        "turnover, estimated_cost, pre_trade_volatility, post_trade_volatility, "
        "covariance_lookback, covariance_shrinkage, annualization_factor, "
        "reporting_currency, methodology_version) VALUES "
        "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [run_id, *candidate],
    )
    return 1


def _load_trades(
    connection: duckdb.DuckDBPyConnection,
    run_id: str,
    portfolio_id: str,
    result: RebalanceResult,
) -> int:
    existing = {
        str(row[0]): tuple(row[1:])
        for row in connection.execute(
            "SELECT asset_id, current_weight, target_weight, lower_band, upper_band, "
            "breach_flag, trade_weight, action, estimated_cost, cost_bps, "
            "reporting_currency, methodology_version FROM rebalance_trades "
            "WHERE rebalance_run_id = ?",
            [run_id],
        ).fetchall()
    }
    rows: list[tuple[object, ...]] = []
    for trade in result.trades:
        candidate = (
            trade.current_weight,
            trade.target_weight,
            trade.lower_band,
            trade.upper_band,
            trade.breach_flag,
            trade.trade_weight,
            trade.action,
            trade.estimated_cost,
            trade.cost_bps,
            "CAD",
            METHODOLOGY_VERSION,
        )
        stored = existing.get(trade.asset_id)
        if stored is not None:
            numeric_indexes = {0, 1, 2, 3, 5, 7, 8}
            matches = all(
                abs(float(stored[index]) - float(candidate[index])) <= 1e-8
                if index in numeric_indexes
                else stored[index] == candidate[index]
                for index in range(len(candidate))
            )
            if not matches:
                raise ValueError(f"Rebalance trade revision conflict for {run_id}/{trade.asset_id}")
            continue
        rows.append((run_id, portfolio_id, trade.asset_id, *candidate))
    if rows:
        connection.executemany(
            "INSERT INTO rebalance_trades (rebalance_run_id, portfolio_id, asset_id, "
            "current_weight, target_weight, lower_band, upper_band, breach_flag, "
            "trade_weight, action, estimated_cost, cost_bps, reporting_currency, "
            "methodology_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)
