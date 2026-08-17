"""Command-line entry point for governed stress testing."""

import argparse
from datetime import date
from pathlib import Path

from institutional_portfolio.stress_testing.pipeline import generate_stress_tests


def main() -> None:
    """Generate and persist the governed scenario set."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database_path", type=Path)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    summary = generate_stress_tests(args.database_path, args.as_of)
    print(
        f"Stress tests generated: scenarios={summary.scenarios_processed}, "
        f"portfolios={summary.portfolios_processed}, "
        f"scenario_rows_inserted={summary.scenario_rows_inserted}, "
        f"assumptions_inserted={summary.assumption_rows_inserted}, "
        f"results_inserted={summary.result_rows_inserted}, "
        f"methodology={summary.methodology_version}"
    )


if __name__ == "__main__":
    main()
