"""Command-line entry point for creating the DuckDB database."""

import argparse
from pathlib import Path

from institutional_portfolio.database.builder import build_database


def main() -> None:
    """Build a new database at the requested path."""
    parser = argparse.ArgumentParser(description="Build the institutional portfolio DuckDB schema.")
    parser.add_argument("database_path", type=Path, help="Path for the new .duckdb database")
    args = parser.parse_args()
    built_path = build_database(args.database_path)
    print(f"Created DuckDB database: {built_path}")


if __name__ == "__main__":
    main()
