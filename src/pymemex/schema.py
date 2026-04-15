"""Schema introspection: column types, vector columns, version history.

All functions are read-only. They read metadata and light samples only —
never load full columns into memory.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pyarrow as pa

from .core import DatasetInfo


@dataclass(frozen=True)
class ColumnInfo:
    """Metadata for a single column in the dataset schema."""

    name: str
    arrow_type: str
    is_vector: bool
    vector_dim: int | None
    nullable: bool


def inspect_columns(info: DatasetInfo) -> list[ColumnInfo]:
    """Return schema column descriptors with vector detection.

    A "vector" column is defined as `fixed_size_list<float*>[N]` — the
    convention used by Lance and rmcp-memex for embedding storage.
    """
    cols: list[ColumnInfo] = []
    schema: pa.Schema = info.dataset.schema
    for field in schema:
        is_vector = (
            isinstance(field.type, pa.FixedSizeListType)
            and pa.types.is_floating(field.type.value_type)
        )
        vector_dim = field.type.list_size if is_vector else None
        cols.append(
            ColumnInfo(
                name=field.name,
                arrow_type=str(field.type),
                is_vector=is_vector,
                vector_dim=vector_dim,
                nullable=field.nullable,
            )
        )
    return cols


def row_count(info: DatasetInfo) -> int:
    """Total rows in the current version of the dataset."""
    return info.dataset.count_rows()


def version_summary(info: DatasetInfo, last: int = 5) -> list[dict[str, Any]]:
    """Return the tail of the version history (most recent last).

    Each entry has at minimum: {version, timestamp, metadata}.
    """
    versions = info.dataset.versions()
    if last <= 0:
        return versions
    return versions[-last:]


def has_vector_column(info: DatasetInfo) -> ColumnInfo | None:
    """Return the first vector column found, or None."""
    for col in inspect_columns(info):
        if col.is_vector:
            return col
    return None
