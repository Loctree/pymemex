"""CLI smoke tests: pymemex inspect/sample/tables over known fixtures."""

from __future__ import annotations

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
