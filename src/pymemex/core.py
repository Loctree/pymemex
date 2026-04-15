"""Core Lance wrapper with auto layout detection.

Two layouts are supported:
  - "legacy-root": the Lance table sits directly under the db path
    (db/_versions, db/_transactions, db/data). Produced by older Python
    lance ad-hoc pipelines where db-path == table-path.
  - "v2-subtable": the db path holds one or more <name>.lance/ subdirectories,
    each being a standalone table. Produced by current rmcp-memex /
    rust-memex / aicx toolchain.

All access is read-only. This module never mutates the dataset.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import lance

LEGACY_ROOT = "legacy-root"
V2_SUBTABLE = "v2-subtable"


@dataclass(frozen=True)
class DatasetInfo:
    """Opaque handle over an opened Lance dataset."""

    path: Path
    layout: str
    table_name: str | None
    dataset: Any  # lance.LanceDataset (not typed upstream)


def detect_layout(path: Path) -> tuple[str, str | None]:
    """Detect whether `path` is legacy root-as-table or v2 db-with-tables.

    Returns:
        (layout, table_name_hint)
          - ("legacy-root", None) when path directly contains _versions/ + data/
          - ("v2-subtable", "<first_found>") when path has any <name>.lance/ child

    Raises:
        ValueError: if path looks like neither layout.
    """
    if not path.is_dir():
        raise ValueError(f"{path} is not a directory")

    versions = path / "_versions"
    data = path / "data"
    if versions.is_dir() and data.is_dir():
        return LEGACY_ROOT, None

    subtables = sorted(
        p for p in path.iterdir() if p.is_dir() and p.name.endswith(".lance")
    )
    if subtables:
        return V2_SUBTABLE, subtables[0].name[: -len(".lance")]

    raise ValueError(
        f"{path} does not look like a Lance dataset "
        f"(no _versions/+data/ and no *.lance/ subdirectory)"
    )


def list_subtables(path: Path) -> list[str]:
    """List the names of .lance subtables directly under `path` (v2 layout).

    Returns an empty list if the path uses a different layout.
    """
    if not path.is_dir():
        return []
    return sorted(
        p.name[: -len(".lance")]
        for p in path.iterdir()
        if p.is_dir() and p.name.endswith(".lance")
    )


def open_dataset(path: Path, table: str | None = None) -> DatasetInfo:
    """Open a Lance dataset, auto-detecting layout.

    Args:
        path: Database path. May be a legacy root-as-table or v2 db-with-tables.
        table: For v2 layout, pick a specific subtable. If None, the first
            alphabetically-sorted subtable is opened.

    Returns:
        DatasetInfo with the opened `lance.LanceDataset`.

    Raises:
        ValueError: if layout cannot be detected or the requested table
            does not exist.
    """
    layout, auto_table = detect_layout(path)

    if layout == LEGACY_ROOT:
        ds = lance.dataset(str(path))
        return DatasetInfo(path=path, layout=layout, table_name=None, dataset=ds)

    table_name = table or auto_table
    if table_name is None:
        raise ValueError(f"v2 layout under {path} has no .lance subtables")

    table_path = path / f"{table_name}.lance"
    if not table_path.is_dir():
        raise ValueError(
            f"Table {table_name}.lance not found under {path}. "
            f"Available: {list_subtables(path)}"
        )
    ds = lance.dataset(str(table_path))
    return DatasetInfo(path=path, layout=layout, table_name=table_name, dataset=ds)
