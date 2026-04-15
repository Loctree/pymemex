"""CLI smoke tests: pymemex inspect/sample/tables/recover over known fixtures."""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from pymemex.cli import main


class TestInspectCommand:
    def test_legacy_inspect_prints_schema(self, legacy_lance: Path) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["inspect", str(legacy_lance)])
        assert result.exit_code == 0, result.output
        assert "legacy-root" in result.output
        assert "row_count" in result.output
        assert "5" in result.output
        assert "dim=8" in result.output

    def test_v2_inspect_prints_subtable(self, v2_lance: Path) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["inspect", str(v2_lance)])
        assert result.exit_code == 0, result.output
        assert "v2-subtable" in result.output
        assert "memories" in result.output

    def test_invalid_path_exits_nonzero(self, tmp_path: Path) -> None:
        empty = tmp_path / "empty"
        empty.mkdir()
        runner = CliRunner()
        result = runner.invoke(main, ["inspect", str(empty)])
        assert result.exit_code == 2


class TestSampleCommand:
    def test_sample_hides_vectors_by_default(
        self, legacy_lance: Path
    ) -> None:
        runner = CliRunner()
        result = runner.invoke(
            main, ["sample", str(legacy_lance), "-n", "2"]
        )
        assert result.exit_code == 0, result.output
        assert "<vector[8]>" in result.output
        assert "Row 0" in result.output
        assert "id-000" in result.output

    def test_sample_show_vectors_prints_values(
        self, legacy_lance: Path
    ) -> None:
        runner = CliRunner()
        result = runner.invoke(
            main,
            ["sample", str(legacy_lance), "-n", "1", "--show-vectors"],
        )
        assert result.exit_code == 0, result.output
        assert "<vector[" not in result.output


class TestTablesCommand:
    def test_v2_lists_all(self, v2_multi_table_lance: Path) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["tables", str(v2_multi_table_lance)])
        assert result.exit_code == 0, result.output
        assert "alpha" in result.output
        assert "beta" in result.output
        assert "gamma" in result.output

    def test_legacy_warns(self, legacy_lance: Path) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["tables", str(legacy_lance)])
        assert result.exit_code == 0
        assert "legacy" in result.output.lower()


class TestRecoverCommand:
    def test_recover_writes_jsonl_file(
        self, legacy_with_importance: Path, tmp_path: Path
    ) -> None:
        runner = CliRunner()
        output = tmp_path / "out.jsonl"
        result = runner.invoke(
            main,
            [
                "recover",
                str(legacy_with_importance),
                "--namespace",
                "proj:test",
                "-o",
                str(output),
            ],
        )
        assert result.exit_code == 0, result.output
        assert output.exists()
        lines = output.read_text().strip().splitlines()
        assert len(lines) == 6
        for line in lines:
            row = json.loads(line)
            assert row["namespace"] == "proj:test"
            assert "id" in row
            assert "content_hash" in row
            assert "text" in row

    def test_recover_namespace_from_column(
        self, legacy_with_importance: Path, tmp_path: Path
    ) -> None:
        runner = CliRunner()
        output = tmp_path / "out.jsonl"
        result = runner.invoke(
            main,
            [
                "recover",
                str(legacy_with_importance),
                "--namespace-from",
                "project",
                "-o",
                str(output),
            ],
        )
        assert result.exit_code == 0, result.output
        rows = [json.loads(line) for line in output.read_text().splitlines()]
        namespaces = {row["namespace"] for row in rows}
        assert namespaces == {"proj-0", "proj-1", "proj-2"}

    def test_recover_dry_run(
        self, legacy_with_importance: Path, tmp_path: Path
    ) -> None:
        runner = CliRunner()
        output = tmp_path / "out.jsonl"
        result = runner.invoke(
            main,
            [
                "recover",
                str(legacy_with_importance),
                "--namespace",
                "proj:test",
                "--dry-run",
                "-o",
                str(output),
            ],
        )
        assert result.exit_code == 0, result.output
        # Dry-run: no JSONL on disk, stats in stdout instead.
        assert not output.exists()
        assert "would emit" in result.output
        assert "6" in result.output

    def test_recover_missing_namespace_flags_error(
        self, legacy_with_importance: Path
    ) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["recover", str(legacy_with_importance)])
        assert result.exit_code != 0
        assert "namespace" in result.output.lower()

    def test_recover_stdout(
        self, legacy_with_importance: Path
    ) -> None:
        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "recover",
                str(legacy_with_importance),
                "--namespace",
                "proj:stdout",
                "--no-embeddings",
            ],
        )
        assert result.exit_code == 0, result.output
        lines = [line for line in result.output.splitlines() if line.strip().startswith("{")]
        assert len(lines) == 6
        for line in lines:
            row = json.loads(line)
            assert row["namespace"] == "proj:stdout"
            assert row["vector"] is None

    def test_recover_with_filters(
        self, legacy_with_importance: Path, tmp_path: Path
    ) -> None:
        runner = CliRunner()
        output = tmp_path / "filtered.jsonl"
        result = runner.invoke(
            main,
            [
                "recover",
                str(legacy_with_importance),
                "--namespace",
                "proj:filtered",
                "--min-importance",
                "0.5",
                "--permanent-only",
                "-o",
                str(output),
            ],
        )
        assert result.exit_code == 0, result.output
        rows = [json.loads(line) for line in output.read_text().splitlines()]
        # Fixture: importance>=0.5 keeps i=3,4,5; permanent_only keeps i=0,2,4.
        # Intersection: just i=4.
        assert len(rows) == 1
        assert rows[0]["metadata"]["permanent"] is True
        assert rows[0]["metadata"]["importance"] >= 0.5
