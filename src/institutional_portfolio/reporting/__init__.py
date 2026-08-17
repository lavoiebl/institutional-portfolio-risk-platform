"""Power BI export helpers."""

from __future__ import annotations

from importlib import import_module
from typing import Any

__all__ = [
    "POWERBI_EXPORT_CONTRACTS",
    "ExportContract",
    "PowerBIExportSummary",
    "export_powerbi_datasets",
]


def __getattr__(name: str) -> Any:
    """Resolve Power BI convenience exports on first use."""
    if name in __all__:
        module = import_module("institutional_portfolio.reporting.powerbi")
        return getattr(module, name)
    raise AttributeError(name)
