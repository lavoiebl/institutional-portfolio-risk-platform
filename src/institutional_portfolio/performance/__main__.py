"""Command-line entry point for governed performance generation."""

import argparse
from datetime import date
from pathlib import Path

from institutional_portfolio.performance.pipeline import generate_performance_analytics


def main() -> None:
    """Generate and persist one governed performance sample."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database_path", type=Path)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    parser.add_argument("--sample-mode", choices=("CORE", "ALL_OBSERVED"), default="CORE")
    args = parser.parse_args()
    summary = generate_performance_analytics(
        args.database_path, args.as_of, sample_mode=args.sample_mode
    )
    print(
        f"Performance generated: portfolios={summary.portfolios_processed}, "
        f"returns_inserted={summary.portfolio_return_rows_inserted}, "
        f"metrics_inserted={summary.performance_metric_rows_inserted}, "
        f"sample={summary.sample_mode}, methodology={summary.methodology_version}"
    )


if __name__ == "__main__":
    main()
