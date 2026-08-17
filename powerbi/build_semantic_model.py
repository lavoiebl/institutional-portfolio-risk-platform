"""Generate the PBIP TMDL semantic model from governed Power BI export contracts."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from institutional_portfolio.reporting import POWERBI_EXPORT_CONTRACTS

ROOT = Path(__file__).resolve().parents[1]
EXPORT_FOLDER = ROOT / "data" / "powerbi_exports"
TRACKED_EXPORT_FOLDER = r"<PROJECT_ROOT>\data\powerbi_exports"
DEFINITION_FOLDER = (
    ROOT / "powerbi" / "dashboard" / "PortfolioRisk.SemanticModel" / "definition"
)
MEASURES_FILE = ROOT / "powerbi" / "measures.dax"

DATE_COLUMNS = {
    "as_of_date",
    "calendar_date",
    "drawdown_date",
    "drift_return_start_date",
    "effective_date",
    "first_forecast_date",
    "forecast_date",
    "historical_end_date",
    "historical_start_date",
    "last_forecast_date",
    "metric_date",
    "month_start",
    "peak_date",
    "recovery_date",
    "return_date",
    "sample_start_date",
    "weight_as_of_date",
}
BOOLEAN_COLUMNS = {"breach_flag", "is_active", "is_month_end"}
INTEGER_COLUMNS = {
    "annualization_factor",
    "breach_count",
    "covariance_lookback",
    "drift_observation_count",
    "horizon_days",
    "lookback_observations",
    "month_number",
    "observation_count",
    "observations",
    "observed_breaches",
    "quarter_number",
    "window_days",
    "year",
}
DECIMAL_COLUMNS = {
    "active_return",
    "asset_impact",
    "average_breach_loss",
    "average_expected_shortfall_loss",
    "average_var_loss",
    "benchmark_return",
    "component_contribution",
    "confidence_level",
    "contribution",
    "cost_bps",
    "covariance_shrinkage",
    "current_weight",
    "diagonal_shrinkage",
    "drawdown",
    "estimated_cost",
    "expected_breach_rate",
    "expected_breaches",
    "expected_shortfall_loss",
    "kupiec_lr_statistic",
    "kupiec_p_value",
    "lower_band",
    "marginal_contribution",
    "maximum_realized_loss",
    "metric_value",
    "observed_breach_rate",
    "pct_contribution",
    "portfolio_impact",
    "portfolio_return",
    "portfolio_volatility",
    "post_trade_volatility",
    "post_trade_weight",
    "pre_trade_volatility",
    "realized_loss",
    "realized_return",
    "running_peak",
    "stress_portfolio_impact",
    "target_weight",
    "trade_weight",
    "turnover",
    "upper_band",
    "var_loss",
    "wealth_index",
    "weight",
}


RELATIONSHIPS = (
    ("dim_asset_classes", "asset_class_id", "dim_assets", "asset_class_id"),
    ("dim_portfolios", "portfolio_id", "fact_allocations", "portfolio_id"),
    ("dim_portfolios", "portfolio_id", "fact_daily_returns", "portfolio_id"),
    ("dim_portfolios", "portfolio_id", "fact_monthly_returns", "portfolio_id"),
    ("dim_portfolios", "portfolio_id", "fact_performance_metrics", "portfolio_id"),
    ("dim_portfolios", "portfolio_id", "fact_drawdowns", "portfolio_id"),
    ("dim_portfolios", "portfolio_id", "fact_rolling_risk", "portfolio_id"),
    ("dim_portfolios", "portfolio_id", "fact_var_backtests", "portfolio_id"),
    ("dim_portfolios", "portfolio_id", "fact_var_backtest_summary", "portfolio_id"),
    ("dim_portfolios", "portfolio_id", "fact_risk_contributions", "portfolio_id"),
    ("dim_portfolios", "portfolio_id", "fact_stress_tests", "portfolio_id"),
    ("dim_portfolios", "portfolio_id", "fact_rebalance_runs", "portfolio_id"),
    ("dim_assets", "asset_id", "fact_allocations", "asset_id"),
    ("dim_assets", "asset_id", "fact_risk_contributions", "asset_id"),
    ("dim_assets", "asset_id", "fact_stress_tests", "asset_id"),
    ("dim_assets", "asset_id", "fact_rebalance_trades", "asset_id"),
    ("dim_scenarios", "scenario_id", "fact_stress_tests", "scenario_id"),
    ("dim_dates", "calendar_date", "fact_allocations", "effective_date"),
    ("dim_dates", "calendar_date", "fact_daily_returns", "return_date"),
    ("dim_dates", "calendar_date", "fact_monthly_returns", "month_start"),
    ("dim_dates", "calendar_date", "fact_performance_metrics", "as_of_date"),
    ("dim_dates", "calendar_date", "fact_drawdowns", "drawdown_date"),
    ("dim_dates", "calendar_date", "fact_rolling_risk", "metric_date"),
    ("dim_dates", "calendar_date", "fact_var_backtests", "forecast_date"),
    ("dim_dates", "calendar_date", "fact_var_backtest_summary", "last_forecast_date"),
    ("dim_dates", "calendar_date", "fact_risk_contributions", "as_of_date"),
    ("dim_dates", "calendar_date", "fact_rebalance_runs", "as_of_date"),
    ("dim_sample_modes", "sample_mode", "fact_daily_returns", "sample_mode"),
    ("dim_sample_modes", "sample_mode", "fact_monthly_returns", "sample_mode"),
    ("dim_sample_modes", "sample_mode", "fact_performance_metrics", "sample_mode"),
    ("dim_sample_modes", "sample_mode", "fact_drawdowns", "sample_mode"),
    ("dim_sample_modes", "sample_mode", "fact_rolling_risk", "sample_mode"),
    ("dim_sample_modes", "sample_mode", "fact_var_backtests", "sample_mode"),
    ("dim_sample_modes", "sample_mode", "fact_var_backtest_summary", "sample_mode"),
    ("dim_sample_modes", "sample_mode", "fact_risk_contributions", "sample_mode"),
    ("dim_sample_modes", "sample_mode", "fact_stress_tests", "sample_mode"),
    ("dim_sample_modes", "sample_mode", "fact_rebalance_runs", "sample_mode"),
    ("fact_rebalance_runs", "rebalance_run_id", "fact_rebalance_trades", "rebalance_run_id"),
)


def _tmdl_type(column: str) -> str:
    if column in DATE_COLUMNS:
        return "dateTime"
    if column in BOOLEAN_COLUMNS:
        return "boolean"
    if column in INTEGER_COLUMNS:
        return "int64"
    if column in DECIMAL_COLUMNS:
        return "double"
    return "string"


def _m_type(column: str) -> str:
    return {
        "dateTime": "type date",
        "boolean": "type logical",
        "int64": "Int64.Type",
        "double": "type number",
        "string": "type text",
    }[_tmdl_type(column)]


def _column_tmdl(column: str, *, is_key: bool = False) -> str:
    lines = [f"\tcolumn {column}", f"\t\tdataType: {_tmdl_type(column)}"]
    if is_key:
        lines.append("\t\tisKey")
    if column in DATE_COLUMNS:
        lines.append("\t\tformatString: yyyy-mm-dd")
    lines.extend(("\t\tsummarizeBy: none", f"\t\tsourceColumn: {column}"))
    return "\n".join(lines)


def _partition_tmdl(table: str, columns: tuple[str, ...]) -> str:
    transformations = ", ".join(
        f'{{"{column}", {_m_type(column)}}}' for column in columns
    )
    relative_file = f"\\{table}.csv"
    source_step = (
        "\t\t\t\tSource = Csv.Document(Binary.Buffer(File.Contents(ExportFolder & "
        f'"{relative_file}")), [Delimiter = ",", Columns = {len(columns)}, '
        "Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),"
    )
    typed_step = (
        "\t\t\t\tTypedColumns = Table.TransformColumnTypes(PromotedHeaders, "
        f'{{{transformations}}}, "en-CA")'
    )
    return "\n".join(
        (
            f"\tpartition {table} = m",
            "\t\tmode: import",
            "\t\tsource =",
            "\t\t\tlet",
            source_step,
            "\t\t\t\tPromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
            typed_step,
            "\t\t\tin",
            "\t\t\t\tTypedColumns",
        )
    )


def _measure_tmdl() -> str:
    source = MEASURES_FILE.read_text(encoding="utf-8")
    first_measure = source.find("measure ")
    if first_measure < 0:
        raise ValueError("No measures found in measure source.")
    source = source[first_measure:]
    blocks = re.split(r"\n(?=measure )", source.strip())
    rendered: list[str] = []
    for block in blocks:
        lines = block.splitlines()
        if not lines or not lines[0].startswith("measure "):
            raise ValueError("Unexpected measure source format.")
        output = [f"\t{lines[0]}"]
        for line in lines[1:]:
            if line.startswith("formatString:"):
                output.append(f"\t\t{line}")
            elif line:
                output.append(f"\t\t{line}")
            else:
                output.append("")
        output.append("\t\tdisplayFolder: Governed Measures")
        rendered.append("\n".join(output))
    return "\n\n".join(rendered)


def _write_tables() -> None:
    tables_folder = DEFINITION_FOLDER / "tables"
    tables_folder.mkdir(parents=True, exist_ok=True)
    measures = _measure_tmdl()
    for contract in POWERBI_EXPORT_CONTRACTS:
        key_columns = set(contract.business_key)
        table_lines = [f"table {contract.name}"]
        if contract.name == "dim_dates":
            table_lines.append("\tdataCategory: Time")
        table_lines.append("")
        table_lines.extend(
            _column_tmdl(
                column,
                is_key=(
                    len(key_columns) == 1
                    and column in key_columns
                    and contract.name.startswith("dim_")
                ),
            )
            for column in contract.columns
        )
        table_lines.extend(("", _partition_tmdl(contract.name, contract.columns)))
        if contract.name == "fact_performance_metrics":
            table_lines.extend(("", measures))
        (tables_folder / f"{contract.name}.tmdl").write_text(
            "\n\n".join(table_lines) + "\n", encoding="utf-8", newline="\n"
        )
    sample_dimension = """table dim_sample_modes

	column sample_mode
		dataType: string
		isKey
		summarizeBy: none
		sourceColumn: sample_mode

	partition dim_sample_modes = m
		mode: import
		source =
			#table(type table [sample_mode = text], {{"CORE"}, {"ALL_OBSERVED"}})
"""
    (tables_folder / "dim_sample_modes.tmdl").write_text(
        sample_dimension, encoding="utf-8", newline="\n"
    )
    comparison_dimension = """table dim_portfolio_comparison

	column portfolio_id
		dataType: string
		isKey
		summarizeBy: none
		sourceColumn: portfolio_id

	column portfolio_name
		dataType: string
		summarizeBy: none
		sourceColumn: portfolio_name
		sortByColumn: sort_order

	column sort_order
		dataType: int64
		summarizeBy: none
		sourceColumn: sort_order

	partition dim_portfolio_comparison = m
		mode: import
		source =
			#table(
				type table [portfolio_id = text, portfolio_name = text, sort_order = Int64.Type],
				{
					{"POLICY_V1", "Policy", 1},
					{"BENCHMARK_60_40_V1", "60/40 Benchmark", 2},
					{"RISK_PARITY_V1", "Risk Parity", 3},
					{"MINIMUM_VOLATILITY_V1", "Minimum Volatility", 4},
					{"STRESS_RESILIENT_V1", "Stress Resilient", 5}
				}
			)
"""
    (tables_folder / "dim_portfolio_comparison.tmdl").write_text(
        comparison_dimension, encoding="utf-8", newline="\n"
    )


def _write_relationships() -> None:
    lines: list[str] = []
    for one_table, one_column, many_table, many_column in RELATIONSHIPS:
        identifier = uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"institutional-portfolio:{many_table}.{many_column}->{one_table}.{one_column}",
        )
        lines.extend(
            (
                f"relationship {identifier}",
                f"\tfromColumn: {many_table}.{many_column}",
                f"\ttoColumn: {one_table}.{one_column}",
                "",
            )
        )
    (DEFINITION_FOLDER / "relationships.tmdl").write_text(
        "\n".join(lines), encoding="utf-8", newline="\n"
    )


def _write_parameter() -> None:
    content = (
        f'expression ExportFolder = "{TRACKED_EXPORT_FOLDER}" '
        'meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
    )
    (DEFINITION_FOLDER / "expressions.tmdl").write_text(
        content, encoding="utf-8", newline="\n"
    )


def _update_model() -> None:
    model_path = DEFINITION_FOLDER / "model.tmdl"
    content = model_path.read_text(encoding="utf-8")
    updated = content.replace(
        "annotation __PBI_TimeIntelligenceEnabled = 1",
        "annotation __PBI_TimeIntelligenceEnabled = 0",
    )
    if updated != content:
        model_path.write_text(updated, encoding="utf-8", newline="\n")


def main() -> None:
    """Write reproducible TMDL metadata for the dashboard model."""
    if not EXPORT_FOLDER.is_dir():
        raise FileNotFoundError(f"Power BI export folder does not exist: {EXPORT_FOLDER}")
    if not DEFINITION_FOLDER.is_dir():
        raise FileNotFoundError(
            f"PBIP semantic-model definition does not exist: {DEFINITION_FOLDER}"
        )
    _write_tables()
    _write_relationships()
    _write_parameter()
    _update_model()
    print(
        f"Generated {len(POWERBI_EXPORT_CONTRACTS)} export-backed tables, "
        "two semantic helper dimensions, "
        f"{len(RELATIONSHIPS)} relationships, and presentation measures in {DEFINITION_FOLDER}"
    )


if __name__ == "__main__":
    main()
