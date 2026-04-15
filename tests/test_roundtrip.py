"""End-to-end round-trip: write known data, read with pymemex, verify equality.

This is the contract test — if write-side puts X in, read-side must return X.
Both directions must stay in sync or the tool lies.
"""

from __future__ import annotations

from pathlib import Path

import lance
import pyarrow as pa

from pymemex import inspect_columns, open_dataset, row_count
from pymemex.core import LEGACY_ROOT, V2_SUBTABLE, detect_layout


def test_roundtrip_legacy(tmp_path: Path) -> None:
    """Write a legacy-root dataset with 3 deterministic rows; read via pymemex."""
    db = tmp_path / "rt_legacy"
    known = pa.table(
        {
            "id": pa.array(["a", "b", "c"], type=pa.string()),
            "embedding": pa.array(
                [[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]],
                type=pa.list_(pa.float32(), 2),
            ),
            "label": pa.array(["one", "two", "three"], type=pa.string()),
        }
    )
    lance.write_dataset(known, str(db))

    # Read-side contract
    layout, table = detect_layout(db)
    assert layout == LEGACY_ROOT
    assert table is None

    info = open_dataset(db)
    assert row_count(info) == 3

    cols = {c.name: c for c in inspect_columns(info)}
    assert set(cols) == {"id", "embedding", "label"}
    assert cols["embedding"].is_vector is True
    assert cols["embedding"].vector_dim == 2
    assert cols["id"].is_vector is False
    assert cols["label"].is_vector is False

    actual = info.dataset.to_table().to_pylist()
    assert actual == [
        {"id": "a", "embedding": [1.0, 2.0], "label": "one"},
        {"id": "b", "embedding": [3.0, 4.0], "label": "two"},
        {"id": "c", "embedding": [5.0, 6.0], "label": "three"},
    ]


def test_roundtrip_v2_subtable(tmp_path: Path) -> None:
    """Write a v2 db with a single named subtable; read via pymemex auto-detect."""
    db = tmp_path / "rt_v2"
    db.mkdir()
    known = pa.table(
        {
            "id": pa.array(["x", "y"], type=pa.string()),
            "content": pa.array(["first", "second"], type=pa.string()),
        }
    )
    lance.write_dataset(known, str(db / "notes.lance"))

    layout, table = detect_layout(db)
    assert layout == V2_SUBTABLE
    assert table == "notes"

    info = open_dataset(db)
    assert info.table_name == "notes"
    assert row_count(info) == 2

    actual = info.dataset.to_table().to_pylist()
    assert actual == [
        {"id": "x", "content": "first"},
        {"id": "y", "content": "second"},
    ]


def test_roundtrip_v2_multiple_subtables_select_explicit(tmp_path: Path) -> None:
    """Two subtables; explicit selection opens the right one."""
    db = tmp_path / "rt_v2_multi"
    db.mkdir()
    lance.write_dataset(
        pa.table({"id": pa.array(["a"], type=pa.string())}),
        str(db / "first.lance"),
    )
    lance.write_dataset(
        pa.table(
            {"id": pa.array(["b", "c"], type=pa.string())},
        ),
        str(db / "second.lance"),
    )

    # Default picks alphabetically first
    info_default = open_dataset(db)
    assert info_default.table_name == "first"
    assert row_count(info_default) == 1

    # Explicit opens the other
    info_second = open_dataset(db, table="second")
    assert info_second.table_name == "second"
    assert row_count(info_second) == 2
    assert info_second.dataset.to_table().to_pylist() == [
        {"id": "b"},
        {"id": "c"},
    ]
