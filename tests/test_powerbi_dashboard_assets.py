"""Structural checks for the source-controlled Power BI project."""

from __future__ import annotations

import json
from pathlib import Path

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
