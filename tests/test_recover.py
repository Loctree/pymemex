"""Recovery pipeline — config validation, column detection, row emission."""

from __future__ import annotations

import hashlib
from pathlib import Path

import lance
import pyarrow as pa
import pytest

from pymemex import RecoveryConfig, auto_detect_columns, open_dataset, recover


class TestRecoveryConfig:
    def test_static_namespace_ok(self) -> None:
        cfg = RecoveryConfig(namespace="proj:test")
        assert cfg.namespace == "proj:test"
        assert cfg.namespace_from_column is None

    def test_namespace_from_column_ok(self) -> None:
        cfg = RecoveryConfig(namespace_from_column="project")
        assert cfg.namespace_from_column == "project"
        assert cfg.namespace is None

    def test_missing_namespace_raises(self) -> None:
        with pytest.raises(ValueError, match="namespace"):
            RecoveryConfig()

    def test_both_namespace_forms_raises(self) -> None:
        with pytest.raises(ValueError, match="mutually exclusive"):
            RecoveryConfig(namespace="n", namespace_from_column="project")

    def test_defaults(self) -> None:
        cfg = RecoveryConfig(namespace="n")
        assert cfg.include_embeddings is True
        assert cfg.permanent_only is False
        assert cfg.min_importance is None
        assert cfg.importance_column == "importance"
        assert cfg.permanent_column == "permanent"
        assert cfg.metadata_include == []


class TestAutoDetectColumns:
    def test_detects_legacy_columns(self, legacy_with_importance: Path) -> None:
        info = open_dataset(legacy_with_importance)
        cols = auto_detect_columns(info)
        assert cols["id"] == "id"
        assert cols["text"] == "summary"
        assert cols["vector"] == "vector"

    def test_detects_fixture_columns(self, legacy_lance: Path) -> None:
        info = open_dataset(legacy_lance)
        cols = auto_detect_columns(info)
        assert cols["id"] == "id"
        assert cols["text"] == "summary"
        assert cols["vector"] == "vector"

    def test_fallback_to_first_string(self, tmp_path: Path) -> None:
        """No canonical column names — falls back to first string column for id,
        then first remaining string column for text."""
        db = tmp_path / "custom"
        tbl = pa.table(
            {
                "slug": pa.array(["a", "b"], type=pa.string()),
                "body": pa.array(["one", "two"], type=pa.string()),
            }
        )
        lance.write_dataset(tbl, str(db))
        info = open_dataset(db)
        cols = auto_detect_columns(info)
        # 'body' is a text candidate — it should be picked for text, leaving 'slug' for id.
        assert cols["id"] == "slug"
        assert cols["text"] == "body"
        assert cols["vector"] is None

    def test_uuid_preferred_over_fallback(self, tmp_path: Path) -> None:
        db = tmp_path / "uuid"
        tbl = pa.table(
            {
                "name": pa.array(["a", "b"], type=pa.string()),
                "uuid": pa.array(["u1", "u2"], type=pa.string()),
            }
        )
        lance.write_dataset(tbl, str(db))
        info = open_dataset(db)
        cols = auto_detect_columns(info)
        assert cols["id"] == "uuid"
        assert cols["text"] == "name"

    def test_no_strings_at_all(self, tmp_path: Path) -> None:
        db = tmp_path / "nostrings"
        tbl = pa.table({"count": pa.array([1, 2], type=pa.int32())})
        lance.write_dataset(tbl, str(db))
        info = open_dataset(db)
        cols = auto_detect_columns(info)
        assert cols["id"] is None
        assert cols["text"] is None
        assert cols["vector"] is None


class TestRecover:
    def test_basic_emission_with_static_namespace(
        self, legacy_with_importance: Path
    ) -> None:
        cfg = RecoveryConfig(namespace="proj:legacy")
        rows = list(recover(legacy_with_importance, cfg))
        assert len(rows) == 6
        for row in rows:
            assert row["namespace"] == "proj:legacy"
            assert "id" in row
            assert "text" in row
            assert "content_hash" in row
            assert "vector" in row
            assert row["vector"] is not None
            assert len(row["vector"]) == 4  # fixture vector dim

    def test_namespace_from_column(self, legacy_with_importance: Path) -> None:
        cfg = RecoveryConfig(namespace_from_column="project")
        rows = list(recover(legacy_with_importance, cfg))
        assert len(rows) == 6
        # Fixture: project cycles "proj-0", "proj-1", "proj-2"
        namespaces = {row["namespace"] for row in rows}
        assert namespaces == {"proj-0", "proj-1", "proj-2"}

    def test_content_hash_matches(self, legacy_with_importance: Path) -> None:
        cfg = RecoveryConfig(namespace="n")
        rows = list(recover(legacy_with_importance, cfg))
        for row in rows:
            expected = hashlib.sha256(row["text"].encode("utf-8")).hexdigest()[:16]
            assert row["content_hash"] == expected

    def test_min_importance_filter(self, legacy_with_importance: Path) -> None:
        # Importance ramp: 0.0, 0.2, 0.4, 0.6, 0.8, 1.0 — threshold 0.5 keeps 3 rows.
        cfg = RecoveryConfig(namespace="n", min_importance=0.5)
        rows = list(recover(legacy_with_importance, cfg))
        assert len(rows) == 3
        for row in rows:
            assert row["metadata"]["importance"] >= 0.5

    def test_permanent_only_filter(self, legacy_with_importance: Path) -> None:
        # Permanent: True/False alternating starting True — 3 True rows.
        cfg = RecoveryConfig(namespace="n", permanent_only=True)
        rows = list(recover(legacy_with_importance, cfg))
        assert len(rows) == 3
        for row in rows:
            assert row["metadata"]["permanent"] is True

    def test_combined_filters(self, legacy_with_importance: Path) -> None:
        cfg = RecoveryConfig(
            namespace="n", min_importance=0.4, permanent_only=True
        )
        rows = list(recover(legacy_with_importance, cfg))
        # Fixture (i=0..5):
        #   i=0: importance=0.0, permanent=True  -> fails importance
        #   i=1: 0.2, False
        #   i=2: 0.4, True  -> PASSES
        #   i=3: 0.6, False -> fails permanent
        #   i=4: 0.8, True  -> PASSES
        #   i=5: 1.0, False -> fails permanent
        assert len(rows) == 2

    def test_exclude_embeddings(self, legacy_with_importance: Path) -> None:
        cfg = RecoveryConfig(namespace="n", include_embeddings=False)
        rows = list(recover(legacy_with_importance, cfg))
        assert len(rows) == 6
        for row in rows:
            assert row["vector"] is None

    def test_metadata_includes_default_cols(
        self, legacy_with_importance: Path
    ) -> None:
        cfg = RecoveryConfig(namespace="n")
        rows = list(recover(legacy_with_importance, cfg))
        sample = rows[0]
        md = sample["metadata"]
        # Default legacy metadata columns that should surface automatically
        assert "provider" in md
        assert "project" in md
        assert "timestamp" in md
        assert "source_file" in md

    def test_metadata_include_extra(self, legacy_with_importance: Path) -> None:
        cfg = RecoveryConfig(
            namespace="n",
            metadata_include=["importance", "permanent"],
        )
        rows = list(recover(legacy_with_importance, cfg))
        assert "importance" in rows[0]["metadata"]
        assert "permanent" in rows[0]["metadata"]

    def test_override_text_column(self, legacy_with_importance: Path) -> None:
        cfg = RecoveryConfig(namespace="n", text_column="project")
        rows = list(recover(legacy_with_importance, cfg))
        texts = {row["text"] for row in rows}
        assert texts == {"proj-0", "proj-1", "proj-2"}

    def test_override_id_column(self, legacy_with_importance: Path) -> None:
        cfg = RecoveryConfig(namespace="n", id_column="project")
        rows = list(recover(legacy_with_importance, cfg))
        ids = {row["id"] for row in rows}
        assert ids == {"proj-0", "proj-1", "proj-2"}

    def test_id_falls_back_to_content_hash(self, tmp_path: Path) -> None:
        """When no id column can be resolved, use content_hash as id."""
        db = tmp_path / "noid"
        # Override id_column to a column that doesn't exist on rows — the
        # recover path treats missing values as "fall back to content_hash".
        tbl = pa.table(
            {
                "summary": pa.array(["alpha", "beta"], type=pa.string()),
            }
        )
        lance.write_dataset(tbl, str(db))
        cfg = RecoveryConfig(namespace="n", id_column="does_not_exist")
        rows = list(recover(db, cfg))
        assert len(rows) == 2
        # Missing id column -> fall back to content_hash
        for row in rows:
            assert row["id"] == row["content_hash"]

    def test_namespace_from_column_missing_value_raises(
        self, tmp_path: Path
    ) -> None:
        db = tmp_path / "missingns"
        tbl = pa.table(
            {
                "id": pa.array(["a", "b"], type=pa.string()),
                "summary": pa.array(["x", "y"], type=pa.string()),
                "project": pa.array(["p", None], type=pa.string()),
            }
        )
        lance.write_dataset(tbl, str(db))
        cfg = RecoveryConfig(namespace_from_column="project")
        with pytest.raises(ValueError, match="namespace column"):
            list(recover(db, cfg))

    def test_namespace_from_column_is_omitted_from_metadata(
        self, legacy_with_importance: Path
    ) -> None:
        cfg = RecoveryConfig(namespace_from_column="project")
        rows = list(recover(legacy_with_importance, cfg))
        for row in rows:
            # project is the namespace source — it should not also appear in metadata
            assert "project" not in row["metadata"]

    def test_filter_hit_when_column_absent(self, tmp_path: Path) -> None:
        """Rows lacking the importance column when min_importance is set are skipped."""
        db = tmp_path / "no_imp"
        tbl = pa.table(
            {
                "id": pa.array(["a", "b"], type=pa.string()),
                "summary": pa.array(["x", "y"], type=pa.string()),
            }
        )
        lance.write_dataset(tbl, str(db))
        cfg = RecoveryConfig(namespace="n", min_importance=0.5)
        rows = list(recover(db, cfg))
        assert rows == []

    def test_v2_subtable_recovers(self, v2_lance: Path) -> None:
        """Recovery works transparently on v2 db-with-subtables layout."""
        cfg = RecoveryConfig(namespace="proj:v2")
        rows = list(recover(v2_lance, cfg))
        assert len(rows) == 5
        assert all(row["namespace"] == "proj:v2" for row in rows)
