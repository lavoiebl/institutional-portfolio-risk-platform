"""Build a fresh DuckDB database from the governed schema."""

from pathlib import Path

import duckdb

DEFAULT_SCHEMA_PATH = Path(__file__).resolve().parents[3] / "sql" / "01_schema.sql"
DEFAULT_VIEWS_PATH = Path(__file__).resolve().parents[3] / "sql" / "02_reporting_views.sql"


def resolve_database_path(database_path: str | Path) -> Path:
    """Return an existing database path or raise a clear error."""
    path = Path(database_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Database not found: {path}")
    return path


def build_database(
    database_path: str | Path,
    schema_path: str | Path | None = None,
    views_path: str | Path | None = None,
) -> Path:
    """Create the governed schema and return the resolved database path.

    The database must be new or empty. DuckDB raises a clear catalog error if
    the schema is applied twice, preventing an accidental destructive rebuild.
    """
    output_path = Path(database_path).expanduser().resolve()
    selected_schema = Path(schema_path).resolve() if schema_path else DEFAULT_SCHEMA_PATH
    selected_views = Path(views_path).resolve() if views_path else DEFAULT_VIEWS_PATH

    if not selected_schema.is_file():
        raise FileNotFoundError(f"Schema file not found: {selected_schema}")
    if not selected_views.is_file():
        raise FileNotFoundError(f"Reporting views file not found: {selected_views}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    schema_sql = selected_schema.read_text(encoding="utf-8")
    views_sql = selected_views.read_text(encoding="utf-8")

    connection = duckdb.connect(str(output_path))
    try:
        connection.execute(schema_sql)
        connection.execute(views_sql)
    finally:
        connection.close()

    return output_path
