"""CLI entry point.

MVP commands:
  - inspect: layout + schema + version tail
  - sample:  row sample (vectors hidden by default)
  - tables:  list .lance subtables (v2 layout only)

Future:
  - stats:  per-column statistics (null, unique, distributions)
  - export: JSONL export compatible with rmcp-memex import
  - map:    schema mapping rules (YAML) for legacy → rmcp-memex migration
"""

from __future__ import annotations

from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from . import __version__
from .core import LEGACY_ROOT, V2_SUBTABLE, detect_layout, list_subtables, open_dataset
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


if __name__ == "__main__":
    main()
