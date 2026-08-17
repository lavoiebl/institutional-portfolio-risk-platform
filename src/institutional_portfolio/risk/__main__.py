"""Command-line entry point for governed risk generation."""

import argparse
from datetime import date
from pathlib import Path

from institutional_portfolio.risk.backtest_pipeline import generate_var_backtests
from institutional_portfolio.risk.contribution_pipeline import generate_risk_contributions
from institutional_portfolio.risk.pipeline import generate_risk_analytics


def main() -> None:
    """Generate and persist one governed risk sample."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database_path", type=Path)
    parser.add_argument(
        "--analysis", choices=("downside", "contribution", "backtest"), default="downside"
    )
    parser.add_argument("--sample-mode", choices=("CORE", "ALL_OBSERVED"), default="CORE")
    parser.add_argument("--as-of", type=date.fromisoformat)
    args = parser.parse_args()
    if args.analysis == "contribution":
        if args.as_of is None:
            parser.error("--as-of is required for contribution analysis")
        contribution = generate_risk_contributions(args.database_path, args.as_of)
        print(
            f"Risk contributions generated: portfolios={contribution.portfolios_processed}, "
            f"rows_inserted={contribution.rows_inserted}, as_of={contribution.as_of_date}, "
            f"robustness_max_covariance_difference="
            f"{contribution.robustness_max_covariance_difference:.12g}, "
            f"methodology={contribution.methodology_version}"
        )
        return
    if args.analysis == "backtest":
        backtest = generate_var_backtests(args.database_path, sample_mode=args.sample_mode)
        print(
            f"VaR backtests generated: portfolios={backtest.portfolios_processed}, "
            f"rows_inserted={backtest.backtest_rows_inserted}, "
            f"summaries_inserted={backtest.summary_rows_inserted}, "
            f"sample={backtest.sample_mode}, methodology={backtest.methodology_version}"
        )
        return
    summary = generate_risk_analytics(args.database_path, sample_mode=args.sample_mode)
    print(
        f"Risk generated: portfolios={summary.portfolios_processed}, "
        f"drawdowns_inserted={summary.drawdown_rows_inserted}, "
        f"rolling_inserted={summary.rolling_metric_rows_inserted}, "
        f"var_inserted={summary.var_rows_inserted}, sample={summary.sample_mode}, "
        f"methodology={summary.methodology_version}"
    )


if __name__ == "__main__":
    main()
