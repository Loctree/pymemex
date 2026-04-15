"""pymemex — Python companion for the memex family.

Reads any Lance dataset (legacy root-as-table or v2 db-with-subtables layout),
introspects schema, samples, and bridges to rmcp-memex via JSONL contract.

Vibecrafted. with AI Agents by VetCoders (c)2024-2026 The LibraxisAI Team
"""

__version__ = "0.1.0"

from .core import DatasetInfo, detect_layout, list_subtables, open_dataset
from .schema import ColumnInfo, inspect_columns, row_count, version_summary

__all__ = [
    "ColumnInfo",
    "DatasetInfo",
    "__version__",
    "detect_layout",
    "inspect_columns",
    "list_subtables",
    "open_dataset",
    "row_count",
    "version_summary",
]
