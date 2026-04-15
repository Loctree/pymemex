"""CLI entry point.

MVP commands:
  - inspect: layout + schema + version tail
  - sample:  row sample (vectors hidden by default)
  - tables:  list .lance subtables (v2 layout only)
  - recover: emit rmcp-memex-compatible JSONL from a legacy Lance dataset

Future:
  - stats:  per-column statistics (null, unique, distributions)
  - export: JSONL export compatible with rmcp-memex import
  - map:    schema mapping rules (YAML) for legacy → rmcp-memex migration
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from . import __version__
from .core import LEGACY_ROOT, V2_SUBTABLE, detect_layout, list_subtables, open_dataset
from .recover import RecoveryConfig, auto_detect_columns, recover
from .schema import has_vector_column, inspect_columns, row_count, version_summary

console = Console()


@click.group()
@click.version_option(__version__, prog_name="pymemex")
def main() -> None:
    """pymemex — Python companion for the memex family."""


@main.command()
@click.argument(
    "path",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
)
@click.option(
    "--table",
    default=None,
    help="Subtable name (v2 layout only). First found if unset.",
)
def inspect(path: Path, table: str | None) -> None:
    """Inspect a Lance dataset: layout, schema, row count, version history."""
    try:
        layout, _ = detect_layout(path)
    except ValueError as e:
        console.print(f"[red]{e}[/red]")
        raise SystemExit(2) from e

    console.print(f"[bold]{path}[/bold]")
    console.print(f"  layout:     [cyan]{layout}[/cyan]")

    if layout == V2_SUBTABLE:
        tables = list_subtables(path)
        console.print(f"  subtables:  {tables}")

    info = open_dataset(path, table=table)
    if info.table_name:
        console.print(f"  opened:     [green]{info.table_name}.lance[/green]")

    rows = row_count(info)
    console.print(f"  row_count:  [yellow]{rows:,}[/yellow]")
    console.print(f"  version:    {info.dataset.version}")
    console.print(f"  latest:     {info.dataset.latest_version}")

    vec = has_vector_column(info)
    if vec:
        console.print(
            f"  vector:     [magenta]{vec.name}[/magenta] dim={vec.vector_dim}"
        )

    # Schema table
    schema_tbl = Table(title="Schema", show_lines=False)
    schema_tbl.add_column("column", style="cyan", no_wrap=True)
    schema_tbl.add_column("type", style="magenta")
    schema_tbl.add_column("nullable", style="dim")
    schema_tbl.add_column("vector", style="yellow")
    for col in inspect_columns(info):
        vec_label = f"dim={col.vector_dim}" if col.is_vector else ""
        schema_tbl.add_row(col.name, col.arrow_type, str(col.nullable), vec_label)
    console.print(schema_tbl)

    # Version tail
    versions = version_summary(info, last=5)
    console.print(f"\n[bold]Last {len(versions)} versions:[/bold]")
    for v in versions:
        ts = v.get("timestamp")
        meta = v.get("metadata") or {}
        rows_in_v = meta.get("total_rows", "?")
        size = meta.get("total_files_size", "?")
        console.print(
            f"  v{v['version']:>6}  {ts}  rows={rows_in_v:>8}  size={size:>12}"
        )


@main.command()
@click.argument(
    "path",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
)
@click.option("-n", "--limit", default=3, type=int, help="Number of rows to sample")
@click.option("--table", default=None, help="Subtable name (v2 layout only)")
@click.option(
    "--show-vectors/--hide-vectors",
    default=False,
    help="Print raw vector values (default: hide, show dim only)",
)
@click.option(
    "--max-chars",
    default=200,
    type=int,
    help="Truncate string values to this many characters",
)
def sample(
    path: Path,
    limit: int,
    table: str | None,
    show_vectors: bool,
    max_chars: int,
) -> None:
    """Sample rows from a Lance dataset (vectors hidden by default)."""
    info = open_dataset(path, table=table)
    tbl = info.dataset.to_table(limit=limit)
    rows = tbl.to_pylist()
    vec_cols = {c.name for c in inspect_columns(info) if c.is_vector}

    for i, row in enumerate(rows):
        console.print(f"\n[bold cyan]Row {i}:[/bold cyan]")
        for k, v in row.items():
            if k in vec_cols and not show_vectors:
                dim = len(v) if v is not None else 0
                console.print(f"  [dim]{k}[/dim]: [dim]<vector[{dim}]>[/dim]")
                continue
            text = repr(v) if not isinstance(v, str) else v
            if len(text) > max_chars:
                text = text[:max_chars] + "…"
            console.print(f"  [cyan]{k}[/cyan]: {text}")


@main.command()
@click.argument(
    "path",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
)
def tables(path: Path) -> None:
    """List .lance subtables under a v2 db path."""
    try:
        layout, _ = detect_layout(path)
    except ValueError as e:
        console.print(f"[red]{e}[/red]")
        raise SystemExit(2) from e

    if layout == LEGACY_ROOT:
        console.print(
            f"[yellow]{path} is a legacy root-as-table layout — "
            f"no subtables to list.[/yellow]"
        )
        return

    for name in list_subtables(path):
        console.print(name)


@click.command(name="recover")
@click.argument(
    "path",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
)
@click.option("--namespace", default=None, help="Static namespace to inject on every row.")
@click.option(
    "--namespace-from",
    "namespace_from",
    default=None,
    help="Column whose value becomes the per-row namespace.",
)
@click.option("--text-column", default=None, help="Override text column (auto-detect if unset).")
@click.option("--id-column", default=None, help="Override id column (auto-detect if unset).")
@click.option(
    "--vector-column",
    default=None,
    help="Override vector column (auto-detect if unset).",
)
@click.option(
    "-m",
    "--metadata-include",
    "metadata_include",
    multiple=True,
    help="Include an extra column in metadata (repeatable: -m provider -m project).",
)
@click.option(
    "--min-importance",
    type=float,
    default=None,
    help="Skip rows whose importance column is below this threshold.",
)
@click.option(
    "--permanent-only",
    is_flag=True,
    default=False,
    help="Only emit rows where permanent=True.",
)
@click.option(
    "--include-embeddings/--no-embeddings",
    default=True,
    help="Include vector column in output rows (default: on).",
)
@click.option("--table", default=None, help="Subtable name (v2 layout only).")
@click.option(
    "-o",
    "--output",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="JSONL output file (default: stdout).",
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Print stats + detected columns; do not emit JSONL.",
)
def recover_cmd(
    path: Path,
    namespace: str | None,
    namespace_from: str | None,
    text_column: str | None,
    id_column: str | None,
    vector_column: str | None,
    metadata_include: tuple[str, ...],
    min_importance: float | None,
    permanent_only: bool,
    include_embeddings: bool,
    table: str | None,
    output: Path | None,
    dry_run: bool,
) -> None:
    """Recover a legacy Lance dataset into rmcp-memex-compatible JSONL rows."""
    if namespace is None and namespace_from is None:
        console.print(
            "[red]error:[/red] provide either --namespace or --namespace-from."
        )
        raise SystemExit(2)

    try:
        config = RecoveryConfig(
            text_column=text_column,
            id_column=id_column,
            vector_column=vector_column,
            namespace=namespace,
            namespace_from_column=namespace_from,
            metadata_include=list(metadata_include),
            min_importance=min_importance,
            permanent_only=permanent_only,
            include_embeddings=include_embeddings,
        )
    except ValueError as e:
        console.print(f"[red]error:[/red] {e}")
        raise SystemExit(2) from e

    if dry_run:
        info = open_dataset(path, table=table)
        detected = auto_detect_columns(info)
        resolved = {
            "id": config.id_column or detected["id"],
            "text": config.text_column or detected["text"],
            "vector": config.vector_column or detected["vector"],
        }
        total_rows = row_count(info)

        console.print(f"[bold]{path}[/bold]")
        if info.table_name:
            console.print(f"  table:          [green]{info.table_name}[/green]")
        console.print(f"  total rows:     [yellow]{total_rows:,}[/yellow]")
        console.print(f"  detected id:    [cyan]{resolved['id']}[/cyan]")
        console.print(f"  detected text:  [cyan]{resolved['text']}[/cyan]")
        console.print(f"  detected vec:   [cyan]{resolved['vector']}[/cyan]")
        if config.namespace is not None:
            console.print(f"  namespace:      [magenta]{config.namespace}[/magenta] (static)")
        else:
            console.print(
                f"  namespace:      [magenta]<from {config.namespace_from_column}>[/magenta]"
            )
        if config.min_importance is not None:
            console.print(f"  min importance: {config.min_importance}")
        if config.permanent_only:
            console.print("  permanent only: true")

        # Count survivors without emitting JSONL.
        emitted = 0
        for _ in recover(path, config, table=table):
            emitted += 1
        console.print(f"  would emit:     [yellow]{emitted:,}[/yellow] rows")
        return

    # Real emission
    if output is not None:
        handle = output.open("w", encoding="utf-8")
        close_handle = True
    else:
        handle = sys.stdout
        close_handle = False

    try:
        for row in recover(path, config, table=table):
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    finally:
        if close_handle:
            handle.close()


# Register under the CLI name "recover". Using click.command + add_command
# rather than @main.command so the Python function name (recover_cmd) does not
# shadow the imported recover() helper used above.
main.add_command(recover_cmd)


if __name__ == "__main__":
    main()
