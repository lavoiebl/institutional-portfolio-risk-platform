"""Command-line entry point for loading canonical strategic portfolios."""

from __future__ import annotations

import argparse
from pathlib import Path

from institutional_portfolio.portfolio_construction.loader import load_portfolio_specs


def main() -> None:
    """Load the governed portfolio definitions into an existing DuckDB database."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database_path", type=Path)
    args = parser.parse_args()
    summary = load_portfolio_specs(args.database_path)
    print(
        "Portfolio definitions loaded: "
        f"portfolios={summary.portfolios_inserted}, "
        f"portfolio_weights={summary.portfolio_weights_inserted}, "
        f"benchmark_weights={summary.benchmark_weights_inserted}"
    )


if __name__ == "__main__":
    main()
