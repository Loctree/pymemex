"""Shared pytest fixtures.

Build minimal Lance datasets in both supported layouts using pyarrow + lance
write APIs directly. Tests assert that pymemex reads back exactly what we wrote.
"""

from __future__ import annotations

import random
from pathlib import Path

import lance
import pyarrow as pa
import pytest

FIXTURE_ROWS = 5
FIXTURE_VECTOR_DIM = 8


def _make_table(rows: int = FIXTURE_ROWS, seed: int = 42) -> pa.Table:
    """Build a pyarrow Table with a stable known schema and deterministic content."""
    rng = random.Random(seed)
    ids = [f"id-{i:03d}" for i in range(rows)]
    vectors = [
        [rng.random() for _ in range(FIXTURE_VECTOR_DIM)] for _ in range(rows)
    ]
    summaries = [f"Content for row {i}" for i in range(rows)]
    importance = [float(i) / rows for i in range(rows)]
    return pa.table(
        {
            "id": pa.array(ids, type=pa.string()),
            "vector": pa.array(
                vectors, type=pa.list_(pa.float32(), FIXTURE_VECTOR_DIM)
            ),
            "summary": pa.array(summaries, type=pa.string()),
            "importance": pa.array(importance, type=pa.float32()),
        }
    )


@pytest.fixture
def legacy_lance(tmp_path: Path) -> Path:
    """Build a legacy root-as-table Lance dataset under tmp_path/db."""
    db = tmp_path / "db"
    lance.write_dataset(_make_table(), str(db))
    return db


@pytest.fixture
def v2_lance(tmp_path: Path) -> Path:
    """Build a v2 db-with-subtables dataset: tmp_path/db/memories.lance/."""
    db = tmp_path / "db"
    db.mkdir()
    lance.write_dataset(_make_table(), str(db / "memories.lance"))
    return db


@pytest.fixture
def v2_multi_table_lance(tmp_path: Path) -> Path:
    """Build v2 with three subtables to test ordering + explicit selection."""
    db = tmp_path / "db"
    db.mkdir()
    lance.write_dataset(_make_table(3, seed=1), str(db / "alpha.lance"))
    lance.write_dataset(_make_table(4, seed=2), str(db / "beta.lance"))
    lance.write_dataset(_make_table(5, seed=3), str(db / "gamma.lance"))
    return db


LEGACY_IMPORTANCE_ROWS = 6
LEGACY_VECTOR_DIM = 4


def _make_legacy_importance_table() -> pa.Table:
    """Mimic the real legacy human_memory schema with importance + permanent."""
    rng = random.Random(17)
    ids = [f"leg-{i:03d}" for i in range(LEGACY_IMPORTANCE_ROWS)]
    vectors = [
        [rng.random() for _ in range(LEGACY_VECTOR_DIM)]
        for _ in range(LEGACY_IMPORTANCE_ROWS)
    ]
    # Importance ramp: 0.0, 0.2, 0.4, 0.6, 0.8, 1.0
    importance = [i / (LEGACY_IMPORTANCE_ROWS - 1) for i in range(LEGACY_IMPORTANCE_ROWS)]
    permanent = [i % 2 == 0 for i in range(LEGACY_IMPORTANCE_ROWS)]
    summaries = [f"Legacy summary {i}" for i in range(LEGACY_IMPORTANCE_ROWS)]
    providers = ["anthropic" if i % 2 == 0 else "openai" for i in range(LEGACY_IMPORTANCE_ROWS)]
    projects = [f"proj-{i % 3}" for i in range(LEGACY_IMPORTANCE_ROWS)]
    timestamps = [f"2025-01-0{i + 1}T12:00:00Z" for i in range(LEGACY_IMPORTANCE_ROWS)]
    source_files = [f"/tmp/src/{i}.md" for i in range(LEGACY_IMPORTANCE_ROWS)]
    return pa.table(
        {
            "id": pa.array(ids, type=pa.string()),
            "vector": pa.array(vectors, type=pa.list_(pa.float32(), LEGACY_VECTOR_DIM)),
            "provider": pa.array(providers, type=pa.string()),
            "project": pa.array(projects, type=pa.string()),
            "timestamp": pa.array(timestamps, type=pa.string()),
            "importance": pa.array(importance, type=pa.float32()),
            "permanent": pa.array(permanent, type=pa.bool_()),
            "summary": pa.array(summaries, type=pa.string()),
            "source_file": pa.array(source_files, type=pa.string()),
        }
    )


@pytest.fixture
def legacy_with_importance(tmp_path: Path) -> Path:
    """Legacy root-as-table dataset matching the human_memory schema.

    Includes importance, permanent, provider, project, timestamp, source_file —
    the columns the recovery pipeline expects when reshaping legacy memory.
    """
    db = tmp_path / "legacy_imp"
    lance.write_dataset(_make_legacy_importance_table(), str(db))
    return db
