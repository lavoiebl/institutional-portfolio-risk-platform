"""Structural checks for the source-controlled Power BI project."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType

from institutional_portfolio.reporting import POWERBI_EXPORT_CONTRACTS

ROOT = Path(__file__).resolve().parents[1]
POWERBI = ROOT / "powerbi"
REPORT = POWERBI / "dashboard" / "PortfolioRisk.Report"
MODEL = POWERBI / "dashboard" / "PortfolioRisk.SemanticModel" / "definition"

EXPECTED_PAGES = [
    "Executive Overview",
    "Asset Allocation",
    "Performance",
    "Risk Dashboard",
    "Risk Contribution",
    "Stress Testing",
    "Rebalancing",
]


def _load_semantic_model_builder() -> ModuleType:
    script = POWERBI / "build_semantic_model.py"
    spec = importlib.util.spec_from_file_location("build_semantic_model", script)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load Power BI semantic-model builder")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _model_snapshot(definition: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(definition)): path.read_bytes()
        for path in sorted(definition.rglob("*.tmdl"))
    }


def test_theme_and_report_binding_are_valid() -> None:
    theme = json.loads((POWERBI / "institutional_theme.json").read_text(encoding="utf-8"))
    binding = json.loads((REPORT / "definition.pbir").read_text(encoding="utf-8"))

    assert theme["name"] == "Institutional Portfolio Review"
    assert len(theme["dataColors"]) >= 7
    assert len(set(theme["dataColors"])) == len(theme["dataColors"])
    assert binding["datasetReference"]["byPath"]["path"] == (
        "../PortfolioRisk.SemanticModel"
    )


def test_measure_catalog_contains_core_finance_measures() -> None:
    lines = (POWERBI / "measures.dax").read_text(encoding="utf-8").splitlines()
    measures = {line.split("'", 2)[1] for line in lines if line.startswith("measure '")}

    assert len(measures) >= 25
    assert {
        "Annualized Return",
        "Annualized Volatility",
        "Maximum Drawdown",
        "Latest VaR Loss",
        "Latest Expected Shortfall Loss",
        "Stress Portfolio Impact",
        "Rebalance Recommendation",
        "VaR Coverage Status",
    } <= measures


def test_semantic_model_has_expected_tables_relationships_and_portable_source() -> None:
    tables = sorted((MODEL / "tables").glob("*.tmdl"))
    relationships = (MODEL / "relationships.tmdl").read_text(encoding="utf-8")
    model = (MODEL / "model.tmdl").read_text(encoding="utf-8")
    expressions = (MODEL / "expressions.tmdl").read_text(encoding="utf-8")

    assert len(tables) == 19
    assert relationships.count("relationship ") == 38
    assert "crossFilteringBehavior:" not in relationships
    assert "isActive: false" not in relationships
    assert "annotation __PBI_TimeIntelligenceEnabled = 0" in model
    assert "<PROJECT_ROOT>\\data\\powerbi_exports" in expressions
    assert "C:\\Users\\" not in expressions

    for table in tables:
        content = table.read_text(encoding="utf-8")
        assert content.startswith("table ")
        if table.stem not in {"dim_sample_modes", "dim_portfolio_comparison"}:
            assert "File.Contents(ExportFolder" in content


def test_semantic_model_has_unique_lineage_tags_and_required_annotations() -> None:
    table_files = sorted((MODEL / "tables").glob("*.tmdl"))
    lineage_tags: list[str] = []
    for table_file in table_files:
        content = table_file.read_text(encoding="utf-8")
        tags = re.findall(r"lineageTag: ([0-9a-f-]{36})", content)
        generated_objects = 1 + content.count("\n\tcolumn ") + content.count("\n\tmeasure ")
        assert len(tags) == generated_objects
        assert content.count("dataType: dateTime") == content.count(
            "annotation UnderlyingDateTimeDataType = Date"
        )
        lineage_tags.extend(tags)

    expressions = (MODEL / "expressions.tmdl").read_text(encoding="utf-8")
    expression_tags = re.findall(r"lineageTag: ([0-9a-f-]{36})", expressions)
    assert len(expression_tags) == 1
    assert "annotation PBI_ResultType = Text" in expressions
    lineage_tags.extend(expression_tags)
    assert len(lineage_tags) == len(set(lineage_tags))


def test_semantic_model_builder_is_byte_stable(tmp_path: Path) -> None:
    builder = _load_semantic_model_builder()
    export_folder = tmp_path / "exports"
    definition = tmp_path / "definition"
    export_folder.mkdir()
    definition.mkdir()
    (definition / "model.tmdl").write_text(
        "model Model\n\nannotation __PBI_TimeIntelligenceEnabled = 1\n",
        encoding="utf-8",
    )
    builder.EXPORT_FOLDER = export_folder
    builder.DEFINITION_FOLDER = definition

    builder.main()
    first = _model_snapshot(definition)
    builder.main()
    assert _model_snapshot(definition) == first


def test_risk_contribution_header_visuals_do_not_overlap() -> None:
    pages = REPORT / "definition" / "pages"
    risk_page = next(
        page
        for page in pages.iterdir()
        if page.is_dir()
        and json.loads((page / "page.json").read_text(encoding="utf-8"))["displayName"]
        == "Risk Contribution"
    )
    title = json.loads(
        (risk_page / "visuals" / "title_risk_contribution" / "visual.json").read_text(
            encoding="utf-8"
        )
    )["position"]
    inputs = json.loads(
        (risk_page / "visuals" / "risk_contribution_inputs" / "visual.json").read_text(
            encoding="utf-8"
        )
    )["position"]

    horizontal_overlap = min(title["x"] + title["width"], inputs["x"] + inputs["width"]) - max(
        title["x"], inputs["x"]
    )
    vertical_overlap = min(title["y"] + title["height"], inputs["y"] + inputs["height"]) - max(
        title["y"], inputs["y"]
    )
    assert horizontal_overlap <= 0 or vertical_overlap <= 0


def test_report_contains_the_expected_seven_pages() -> None:
    pages_root = REPORT / "definition" / "pages"
    metadata = json.loads((pages_root / "pages.json").read_text(encoding="utf-8"))
    pages = [
        json.loads((pages_root / page_id / "page.json").read_text(encoding="utf-8"))
        for page_id in metadata["pageOrder"]
    ]

    assert [page["displayName"] for page in pages] == EXPECTED_PAGES
    assert all(page["width"] == 1280 and page["height"] == 720 for page in pages)
    assert metadata["activePageName"] == metadata["pageOrder"][0]

    for page_id in metadata["pageOrder"]:
        visuals = pages_root / page_id / "visuals"
        assert len(list(visuals.glob("title_*/visual.json"))) == 1
        assert len(list(visuals.glob("page_navigator/visual.json"))) == 1


def test_performance_facts_preserve_return_lineage_and_current_portfolio_ids() -> None:
    contracts = {contract.name: contract for contract in POWERBI_EXPORT_CONTRACTS}
    for table_name in (
        "fact_daily_returns",
        "fact_monthly_returns",
        "fact_performance_metrics",
    ):
        contract = contracts[table_name]
        assert "source_return_methodology_version" in contract.columns
        content = (MODEL / "tables" / f"{table_name}.tmdl").read_text(encoding="utf-8")
        assert "column source_return_methodology_version" in content
        assert f"Columns = {len(contract.columns)}" in content

    comparison = (MODEL / "tables" / "dim_portfolio_comparison.tmdl").read_text(
        encoding="utf-8"
    )
    assert "RISK_PARITY_V2" in comparison
    assert "MINIMUM_VOLATILITY_V2" in comparison
    assert "RISK_PARITY_V1" not in comparison
    assert "MINIMUM_VOLATILITY_V1" not in comparison

    rebalance_contract = contracts["fact_rebalance_runs"]
    assert "assumed_reset_date" in rebalance_contract.columns
    rebalance_model = (MODEL / "tables" / "fact_rebalance_runs.tmdl").read_text(
        encoding="utf-8"
    )
    assert "column assumed_reset_date" in rebalance_model
    assert f"Columns = {len(rebalance_contract.columns)}" in rebalance_model


def test_report_preserves_finance_interpretation_labels() -> None:
    report_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (REPORT / "definition" / "pages").glob("**/visual.json")
    )

    assert "HYPOTHETICAL" in report_text
    assert "Not Approved or Executed" in report_text
    assert "Realized Loss vs 95% One-Day VaR" in report_text
    assert "VaR Coverage" in report_text


def test_dashboard_documentation_covers_setup_and_all_pages() -> None:
    guide = (POWERBI / "dashboard_build_guide.md").read_text(encoding="utf-8")
    contract = (POWERBI / "export_contract.md").read_text(encoding="utf-8")

    assert all(page in guide for page in EXPECTED_PAGES)
    assert "ExportFolder" in guide
    assert "proposed rather than executed" in guide
    assert "17 datasets" in contract
