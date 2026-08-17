.PHONY: help setup build-db ingest-data load-portfolios optimization-sensitivity performance risk risk-contribution var-backtest stress rebalance export-powerbi synthetic-powerbi-demo test lint ci format

help:
	@echo "Available: setup build-db ingest-data load-portfolios optimization-sensitivity performance risk risk-contribution var-backtest stress rebalance export-powerbi synthetic-powerbi-demo test lint ci format"

setup:
	python -m pip install -e ".[dev,data]"

test:
	python -m pytest

lint:
	python -m ruff check .
	python -m mypy src

ci: lint test

format:
	python -m ruff format .
	python -m ruff check --fix .

build-db:
	python -m institutional_portfolio.database data/processed/portfolio.duckdb

ingest-data:
	python -m institutional_portfolio.data_ingestion data/processed/portfolio.duckdb

load-portfolios:
	python -m institutional_portfolio.portfolio_construction data/processed/portfolio.duckdb

optimization-sensitivity:
	python -m institutional_portfolio.portfolio_construction.sensitivity data/processed/portfolio.duckdb --as-of 2026-07-17

performance:
	python -m institutional_portfolio.performance data/processed/portfolio.duckdb --as-of 2026-07-17 --sample-mode CORE
	python -m institutional_portfolio.performance data/processed/portfolio.duckdb --as-of 2026-07-17 --sample-mode ALL_OBSERVED

risk:
	python -m institutional_portfolio.risk data/processed/portfolio.duckdb --sample-mode CORE
	python -m institutional_portfolio.risk data/processed/portfolio.duckdb --sample-mode ALL_OBSERVED

risk-contribution:
	python -m institutional_portfolio.risk data/processed/portfolio.duckdb --analysis contribution --as-of 2026-07-17

var-backtest:
	python -m institutional_portfolio.risk data/processed/portfolio.duckdb --analysis backtest --sample-mode CORE
	python -m institutional_portfolio.risk data/processed/portfolio.duckdb --analysis backtest --sample-mode ALL_OBSERVED

stress:
	python -m institutional_portfolio.stress_testing data/processed/portfolio.duckdb --as-of 2026-07-17

rebalance:
	python -m institutional_portfolio.rebalancing data/processed/portfolio.duckdb --as-of 2026-07-17

export-powerbi:
	python -m institutional_portfolio.reporting data/processed/portfolio.duckdb --output data/powerbi_exports --as-of 2026-07-17

synthetic-powerbi-demo:
	python scripts/build_synthetic_powerbi_demo.py
