"""pymemex — Python companion for the memex family.

Recovers legacy Python-lance datasets (root-as-table layout, flat schema,
no namespace) and reshapes them into rmcp-memex-native chunks ready for
indexing. Introspection (inspect / sample / tables) supports exploration
before recovery; `recover` + namespace injection is the core value-add.

Family:
  rust-memex   — core semantic retrieval library (Rust)
  rmcp-memex   — MCP server over rust-memex
  aicx         — canonical agent-session corpus
  pymemex      — Python recovery + introspection bridge (this)

Vibecrafted. with AI Agents by VetCoders (c)2024-2026 The LibraxisAI Team
"""

__version__ = "0.2.0"

from .core import DatasetInfo, detect_layout, list_subtables, open_dataset
from .recover import RecoveryConfig, auto_detect_columns, recover
from .schema import ColumnInfo, inspect_columns, row_count, version_summary

__all__ = [
    "ColumnInfo",
    "DatasetInfo",
    "RecoveryConfig",
    "__version__",
    "auto_detect_columns",
    "detect_layout",
    "inspect_columns",
    "list_subtables",
    "open_dataset",
    "recover",
    "row_count",
    "version_summary",
]
