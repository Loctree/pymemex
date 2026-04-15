# pymemex

Python companion for the memex family. Reads any Lance dataset — legacy or current layout — introspects schema, samples, and bridges to `rmcp-memex` via JSONL.

## Why this exists

The memex family uses LanceDB, but real-world datasets come in two shapes:

- **Legacy root-as-table**: `<db>/{_versions,_transactions,data}` — produced by older Python-lance ad-hoc pipelines where db-path == table-path.
- **v2 db-with-subtables**: `<db>/<name>.lance/` — current layout used by `rmcp-memex`, `rust-memex`, `aicx`.

`rmcp-memex 0.5.x` only reads v2. `pymemex` reads **both**, so you can inspect, sample, and eventually migrate legacy data without touching the originals.

## Family

| Tool | Language | Role |
|---|---|---|
| [rust-memex](https://github.com/Loctree/rust-memex) | Rust | Core semantic retrieval library (embedding + BM25 over LanceDB) |
| [rmcp-memex](https://github.com/Loctree/rmcp-memex) | Rust | MCP server over `rust-memex` |
| [aicx](https://github.com/Loctree/aicx) | Rust | Canonical corpus + MCP (session ingest) |
| **pymemex** *(this)* | Python | Introspection + legacy bridge |

## Install

Dev install from source:

```bash
git clone https://github.com/Loctree/pymemex
cd pymemex
uv sync
```

Run via uv without activating a venv:

```bash
uv run pymemex --help
```

## Usage

### Inspect a Lance dataset (auto-detects layout)

```bash
uv run pymemex inspect /path/to/lancedb
```

Works for both layouts. Shows:
- detected layout (`legacy-root` vs `v2-subtable`)
- subtable list (v2 only)
- schema with vector column detection (dim)
- row count, latest version
- last 5 versions with row/size deltas

### Sample rows (vectors hidden by default)

```bash
uv run pymemex sample /path/to/lancedb -n 5
uv run pymemex sample /path/to/lancedb -n 2 --show-vectors
```

### List subtables (v2 layout)

```bash
uv run pymemex tables /path/to/lancedb
```

## Programmatic API

```python
from pathlib import Path
from pymemex import open_dataset, inspect_columns, row_count

info = open_dataset(Path("/path/to/lancedb"))
print(info.layout, info.table_name, row_count(info))
for col in inspect_columns(info):
    print(col.name, col.arrow_type, col.is_vector, col.vector_dim)
```

All helpers are read-only. `pymemex` never mutates the source dataset.

## Roadmap

- [x] `inspect` — layout detection, schema, version summary
- [x] `sample` — pretty sample (vectors hidden)
- [x] `tables` — subtable listing
- [ ] `stats` — per-column statistics (null %, unique %, distributions)
- [ ] `export` — JSONL export compatible with `rmcp-memex import`
- [ ] `map` — schema mapping rules (YAML) for legacy → rmcp-memex migration
- [ ] `embed` — re-embedding via pluggable endpoint (Ollama/MLX/OpenAI)

## License

BUSL-1.1 (see `LICENSE`). Change License: Apache 2.0 on 2030-04-15.

---

Vibecrafted. with AI Agents by VetCoders (c)2024-2026 The LibraxisAI Team
