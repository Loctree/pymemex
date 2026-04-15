"""Core layout detection + dataset open — read-side verification."""

from __future__ import annotations

from pathlib import Path

import pytest

from pymemex import detect_layout, list_subtables, open_dataset
from pymemex.core import LEGACY_ROOT, V2_SUBTABLE


class TestDetectLayout:
    def test_legacy_layout(self, legacy_lance: Path) -> None:
        layout, table = detect_layout(legacy_lance)
        assert layout == LEGACY_ROOT
        assert table is None

    def test_v2_layout(self, v2_lance: Path) -> None:
        layout, table = detect_layout(v2_lance)
        assert layout == V2_SUBTABLE
        assert table == "memories"

    def test_v2_picks_first_alphabetical(
        self, v2_multi_table_lance: Path
    ) -> None:
        layout, table = detect_layout(v2_multi_table_lance)
        assert layout == V2_SUBTABLE
        assert table == "alpha"

    def test_empty_dir_raises(self, tmp_path: Path) -> None:
        empty = tmp_path / "empty"
        empty.mkdir()
        with pytest.raises(ValueError, match="does not look like"):
            detect_layout(empty)

    def test_file_path_raises(self, tmp_path: Path) -> None:
        f = tmp_path / "afile.txt"
        f.write_text("not a dir")
        with pytest.raises(ValueError, match="not a directory"):
            detect_layout(f)


class TestListSubtables:
    def test_v2_lists_sorted(self, v2_multi_table_lance: Path) -> None:
        assert list_subtables(v2_multi_table_lance) == ["alpha", "beta", "gamma"]

    def test_legacy_returns_empty(self, legacy_lance: Path) -> None:
        assert list_subtables(legacy_lance) == []

    def test_missing_dir_returns_empty(self, tmp_path: Path) -> None:
        assert list_subtables(tmp_path / "nonexistent") == []


class TestOpenDataset:
    def test_opens_legacy(self, legacy_lance: Path) -> None:
        info = open_dataset(legacy_lance)
        assert info.layout == LEGACY_ROOT
        assert info.table_name is None
        assert info.dataset.count_rows() == 5

    def test_opens_v2_default_table(self, v2_lance: Path) -> None:
        info = open_dataset(v2_lance)
        assert info.layout == V2_SUBTABLE
        assert info.table_name == "memories"
        assert info.dataset.count_rows() == 5

    def test_opens_v2_explicit_table(self, v2_multi_table_lance: Path) -> None:
        info = open_dataset(v2_multi_table_lance, table="beta")
        assert info.table_name == "beta"
        assert info.dataset.count_rows() == 4

    def test_opens_v2_last_alphabetical(
        self, v2_multi_table_lance: Path
    ) -> None:
        info = open_dataset(v2_multi_table_lance, table="gamma")
        assert info.table_name == "gamma"
        assert info.dataset.count_rows() == 5

    def test_unknown_table_raises(self, v2_lance: Path) -> None:
        with pytest.raises(ValueError, match="not found"):
            open_dataset(v2_lance, table="nonexistent")
