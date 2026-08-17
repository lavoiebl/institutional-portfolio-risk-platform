"""Command-line entry point for governed rebalancing recommendations."""

import argparse
from datetime import date
from pathlib import Path

from institutional_portfolio.rebalancing.pipeline import generate_rebalance_recommendations


def main() -> None:
    """Generate and persist current band-monitoring recommendations."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database_path", type=Path)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    summary = generate_rebalance_recommendations(args.database_path, args.as_of)
    print(
        f"Rebalancing generated: portfolios={summary.portfolios_processed}, "
        f"recommendations={summary.rebalance_recommendations}, "
        f"rules_inserted={summary.rule_rows_inserted}, "
        f"runs_inserted={summary.run_rows_inserted}, "
        f"trades_inserted={summary.trade_rows_inserted}, "
        f"methodology={summary.methodology_version}"
    )


if __name__ == "__main__":
    main()
