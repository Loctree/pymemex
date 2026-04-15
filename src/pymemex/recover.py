"""Recovery pipeline: legacy Python-lance datasets → rmcp-memex-compatible JSONL.

This module turns "dark matter" legacy memory into import-ready chunks for
`rmcp-memex import`. The canonical example is `~/.ai-memories/human_memory/lancedb`
with schema `{id, vector[4096], provider, project, timestamp, importance,
permanent, summary, source_file, embedded_at}` — 24k rows without namespace,
which the memex family cannot reason about until a namespace is injected.

Output row shape (one per JSONL line):
    {
        "id": str,
        "namespace": str,
        "text": str,
        "vector": list[float] | None,
        "content_hash": str,
        "metadata": dict
    }
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, model_validator

from .core import DatasetInfo, open_dataset
from .schema import has_vector_column, inspect_columns

# Columns that carry recovery-relevant metadata when present on legacy rows.
_DEFAULT_METADATA_COLUMNS = (
    "provider",
    "project",
    "timestamp",
    "source_file",
    "embedded_at",
)

_ID_CANDIDATES = ("id", "uuid", "_id")
_TEXT_CANDIDATES = ("text", "summary", "content", "body")


class RecoveryConfig(BaseModel):
    """Configuration for a recovery run over a legacy Lance dataset."""

    text_column: str | None = None
    id_column: str | None = None
    vector_column: str | None = None
    namespace: str | None = None
    namespace_from_column: str | None = None
    metadata_include: list[str] = Field(default_factory=list)
    min_importance: float | None = None
    permanent_only: bool = False
    include_embeddings: bool = True
    importance_column: str = "importance"
    permanent_column: str = "permanent"

    @model_validator(mode="after")
    def _validate_namespace(self) -> RecoveryConfig:
        if self.namespace is None and self.namespace_from_column is None:
            raise ValueError(
                "RecoveryConfig requires either 'namespace' (static) or "
                "'namespace_from_column' (per-row)."
            )
        if self.namespace is not None and self.namespace_from_column is not None:
            raise ValueError(
                "'namespace' and 'namespace_from_column' are mutually exclusive."
            )
        return self


def auto_detect_columns(info: DatasetInfo) -> dict[str, str | None]:
    """Heuristic column discovery.

    Returns a mapping with keys ``id``, ``text``, ``vector``. Any key may be
    ``None`` when no plausible column exists in the schema.

    Rules:
        - ``id``: first match in ``id_candidates`` (``id``, ``uuid``, ``_id``),
          else the first string column in the schema, else ``None``.
        - ``text``: first match in ``text_candidates`` (``text``, ``summary``,
          ``content``, ``body``), else the first string column not already
          claimed as id, else ``None``.
        - ``vector``: the first ``fixed_size_list<float*>`` column (via
          :func:`pymemex.schema.has_vector_column`), else ``None``.
    """
    cols = inspect_columns(info)
    by_name = {c.name: c for c in cols}
    string_cols = [c.name for c in cols if c.arrow_type == "string"]

    id_col: str | None = None
    for candidate in _ID_CANDIDATES:
        if candidate in by_name:
            id_col = candidate
            break
    if id_col is None and string_cols:
        id_col = string_cols[0]

    text_col: str | None = None
    for candidate in _TEXT_CANDIDATES:
        if candidate in by_name:
            text_col = candidate
            break
    if text_col is None:
        for name in string_cols:
            if name != id_col:
                text_col = name
                break

    vec_info = has_vector_column(info)
    vector_col = vec_info.name if vec_info is not None else None

    return {"id": id_col, "text": text_col, "vector": vector_col}


def _resolve_columns(
    info: DatasetInfo, config: RecoveryConfig
) -> tuple[str | None, str | None, str | None]:
    """Merge auto-detected columns with config overrides."""
    detected = auto_detect_columns(info)
    id_col = config.id_column or detected["id"]
    text_col = config.text_column or detected["text"]
    vector_col = config.vector_column or detected["vector"]
    return id_col, text_col, vector_col


def _content_hash(text: str) -> str:
    """Deterministic short hash of the text payload."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _coerce_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def _apply_filters(row: dict, config: RecoveryConfig) -> bool:
    """Return True when the row should be kept after filters."""
    if config.min_importance is not None:
        value = row.get(config.importance_column)
        if value is None:
            return False
        try:
            if float(value) < config.min_importance:
                return False
        except (TypeError, ValueError):
            return False
    return not (
        config.permanent_only and not bool(row.get(config.permanent_column))
    )


def _resolve_namespace(row: dict, config: RecoveryConfig) -> str:
    if config.namespace is not None:
        return config.namespace
    # namespace_from_column is guaranteed non-None by the validator
    assert config.namespace_from_column is not None
    value = row.get(config.namespace_from_column)
    if value is None:
        raise ValueError(
            f"Row missing namespace column {config.namespace_from_column!r}"
        )
    return str(value)


def _build_metadata(
    row: dict,
    config: RecoveryConfig,
    skip: set[str],
) -> dict[str, Any]:
    """Assemble the metadata dict from the configured includes + known legacy cols."""
    metadata: dict[str, Any] = {}

    # User-requested columns come first — explicit wins over defaults.
    for name in config.metadata_include:
        if name in row and name not in skip:
            metadata[name] = row[name]

    # Always surface legacy recovery metadata when present.
    for name in _DEFAULT_METADATA_COLUMNS:
        if name in metadata or name in skip:
            continue
        if name in row:
            metadata[name] = row[name]

    # Surface importance / permanent when a filter was configured — useful for
    # provenance even after the filter accepts the row.
    for name in (config.importance_column, config.permanent_column):
        if name in metadata or name in skip:
            continue
        if name in row:
            metadata[name] = row[name]

    return metadata


def recover(
    src: Path,
    config: RecoveryConfig,
    table: str | None = None,
) -> Iterator[dict]:
    """Yield rmcp-memex-compatible row dicts from a legacy Lance dataset.

    Args:
        src: Database path (legacy root-as-table or v2 db-with-subtables).
        config: Recovery configuration. Controls column selection, filters,
            namespace injection, and whether to emit vectors.
        table: Optional v2 subtable selector.

    Yields:
        One dict per surviving row with the shape documented at the module
        level. Rows are emitted lazily; callers that need the full list can
        materialise with ``list(recover(...))``.
    """
    info = open_dataset(src, table=table)
    id_col, text_col, vector_col = _resolve_columns(info, config)

    # vector_column is only honored when include_embeddings is on
    effective_vector_col = vector_col if config.include_embeddings else None

    # Columns already claimed by the core row surface — don't duplicate into metadata.
    core_columns: set[str] = set()
    if id_col is not None:
        core_columns.add(id_col)
    if text_col is not None:
        core_columns.add(text_col)
    if effective_vector_col is not None:
        core_columns.add(effective_vector_col)
    if config.namespace_from_column is not None:
        core_columns.add(config.namespace_from_column)

    # MVP: materialise — streaming on top of this is a later optimisation.
    rows = info.dataset.to_table().to_pylist()

    for row in rows:
        if not _apply_filters(row, config):
            continue

        text = _coerce_text(row.get(text_col) if text_col else None)
        content_hash = _content_hash(text)

        raw_id = row.get(id_col) if id_col else None
        row_id = content_hash if raw_id is None or raw_id == "" else str(raw_id)

        namespace = _resolve_namespace(row, config)

        out: dict[str, Any] = {
            "id": row_id,
            "namespace": namespace,
            "text": text,
            "content_hash": content_hash,
            "metadata": _build_metadata(row, config, skip=core_columns),
        }

        if effective_vector_col is not None:
            vec_value = row.get(effective_vector_col)
            out["vector"] = list(vec_value) if vec_value is not None else None
        else:
            out["vector"] = None

        yield out
