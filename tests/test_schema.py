"""Schema introspection — verify columns, vector detection, versions."""

from __future__ import annotations

from pathlib import Path

from pymemex import inspect_columns, open_dataset, row_count, version_summary
from pymemex.schema import has_vector_column


class TestInspectColumns:
    def test_legacy_schema_complete(self, legacy_lance: Path) -> None:
        info = open_dataset(legacy_lance)
        cols = {c.name: c for c in inspect_columns(info)}
        assert set(cols) == {"id", "vector", "summary", "importance"}

    def test_vector_column_detected(self, legacy_lance: Path) -> None:
        info = open_dataset(legacy_lance)
        cols = {c.name: c for c in inspect_columns(info)}
        vec = cols["vector"]
        assert vec.is_vector is True
        assert vec.vector_dim == 8

    def test_non_vector_flagged_false(self, legacy_lance: Path) -> None:
        info = open_dataset(legacy_lance)
        cols = {c.name: c for c in inspect_columns(info)}
        assert cols["id"].is_vector is False
        assert cols["id"].vector_dim is None
        assert cols["summary"].is_vector is False
        assert cols["importance"].is_vector is False

    def test_v2_schema_matches(self, v2_lance: Path) -> None:
        info = open_dataset(v2_lance)
        names = sorted(c.name for c in inspect_columns(info))
        assert names == ["id", "importance", "summary", "vector"]


class TestHasVectorColumn:
    def test_returns_vector_col(self, legacy_lance: Path) -> None:
        info = open_dataset(legacy_lance)
        vec = has_vector_column(info)
        assert vec is not None
        assert vec.name == "vector"
        assert vec.vector_dim == 8


class TestRowCount:
    def test_matches_fixture(self, legacy_lance: Path) -> None:
        info = open_dataset(legacy_lance)
        assert row_count(info) == 5

    def test_v2_default_matches(self, v2_multi_table_lance: Path) -> None:
        info = open_dataset(v2_multi_table_lance)
        assert row_count(info) == 3  # alpha

    def test_v2_explicit_table_matches(
        self, v2_multi_table_lance: Path
    ) -> None:
        info = open_dataset(v2_multi_table_lance, table="gamma")
        assert row_count(info) == 5


class TestVersionSummary:
    def test_at_least_one_version(self, legacy_lance: Path) -> None:
        info = open_dataset(legacy_lance)
        versions = version_summary(info, last=5)
        assert len(versions) >= 1
        assert "version" in versions[0]
        assert "timestamp" in versions[0]
