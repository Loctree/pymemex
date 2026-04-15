# Changelog

All notable changes to pymemex are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.1.0] - 2026-04-15

### Added

- Initial package scaffold (uv + hatchling + pyproject PEP 621).
- `core.detect_layout()` — auto-detects `legacy-root` vs `v2-subtable` Lance layout.
- `core.open_dataset()` — unified open path for both layouts; returns `DatasetInfo`.
- `core.list_subtables()` — enumerates `.lance` subtables under v2 db path.
- `schema.inspect_columns()` — column-wise schema with vector detection.
- `schema.row_count()`, `schema.version_summary()`, `schema.has_vector_column()`.
- `cli inspect` — shows layout, subtables, schema, row count, last 5 versions.
- `cli sample` — row sampling with `--hide-vectors` (default) / `--show-vectors`.
- `cli tables` — subtable listing for v2 layout.
- BUSL-1.1 license (Change Date: 2030-04-15).

### Tests

- **32 tests, 95% line coverage** (pytest + pytest-cov).
- `test_roundtrip.py` — end-to-end write-read contract: build known dataset
  with `pyarrow.Table` + `lance.write_dataset`, then verify every pymemex
  read path (detect_layout, open_dataset, inspect_columns, row_count,
  full row content equality) returns the exact known input.
- `test_core.py` — layout detection (legacy + v2 + multi-table + empty + file).
- `test_schema.py` — column types, vector detection (dim inference), row count.
- `test_cli.py` — click `CliRunner` smoke tests for inspect/sample/tables.
- `conftest.py` — shared `legacy_lance`, `v2_lance`, `v2_multi_table_lance` fixtures.

### Scope note

All operations are read-only. pymemex never mutates the source Lance dataset.
Future `export` and `map` commands will write to separate output files/paths.
