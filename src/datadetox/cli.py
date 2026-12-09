"""The command line program: profile, clean and demo."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from .clean import CleanResult, clean_table
from .io import Loaded, read_table
from .profile import Issue, Profile, profile_table
from .report import clean_markdown, profile_markdown
from .sample import write_sample

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Profile and clean messy CSV and Excel files, and say what changed.",
)
console = Console()


def _load(path: Path, sheet: str | None) -> Loaded:
    try:
        return read_table(path, sheet if sheet is not None else 0)
    except (FileNotFoundError, ValueError) as error:
        console.print(f"[red]Cannot read {path}:[/red] {error}")
        raise typer.Exit(code=1) from error


def _source_line(loaded: Loaded) -> str:
    parts = [loaded.kind.upper()]
    if loaded.encoding:
        parts.append(loaded.encoding)
    if loaded.delimiter:
        parts.append(f"sep {loaded.delimiter!r}")
    if loaded.sheet:
        parts.append(f"sheet {loaded.sheet}")
    if loaded.merged_cells:
        parts.append(f"{loaded.merged_cells} merged cells filled")
    return " · ".join(parts)


def _issues_table(issues: list[Issue]) -> Table:
    table = Table(show_header=True, header_style="bold", box=None, pad_edge=False)
    table.add_column("Column")
    table.add_column("Issue")
    table.add_column("Rows", justify="right")
    table.add_column("Detail")
    for issue in issues:
        table.add_row(
            issue.column or "—",
            issue.label,
            str(issue.count) if issue.count else "",
            issue.detail,
        )
    return table


def _changes_table(result: CleanResult) -> Table:
    table = Table(show_header=True, header_style="bold", box=None, pad_edge=False)
    table.add_column("Action")
    table.add_column("Column")
    table.add_column("Rows", justify="right")
    table.add_column("Detail")
    for change in result.changes:
        table.add_row(
            change.label,
            change.column or "—",
            str(change.rows) if change.rows else "",
            change.detail,
        )
    return table


def _print_profile(profile: Profile, loaded: Loaded) -> None:
    console.print(
        f"[bold]{loaded.path.name}[/bold] · {profile.rows} rows x {profile.columns} columns"
        f" · [dim]{_source_line(loaded)}[/dim]"
    )
    if profile.issues:
        console.print(_issues_table(profile.issues))
        console.print(
            f"[green]{len(profile.fixable)} fixable[/green] · "
            f"[yellow]{len(profile.reviews)} need a decision[/yellow]"
        )
    else:
        console.print("[green]Nothing to report: the table looks clean.[/green]")


def _profile_json(profile: Profile, loaded: Loaded) -> str:
    payload = {
        "file": str(loaded.path),
        "rows": profile.rows,
        "columns": profile.columns,
        "issues": [
            {
                "column": issue.column,
                "kind": issue.kind,
                "rows": issue.count,
                "severity": issue.severity,
                "detail": issue.detail,
            }
            for issue in profile.issues
        ],
        "columns_profile": [
            {
                "name": column.name,
                "kind": column.kind,
                "filled": column.filled,
                "missing": column.missing,
                "distinct": column.distinct,
            }
            for column in profile.columns_profile
        ],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def _write_frame(df, path: Path, separator: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() in {".xlsx", ".xlsm"}:
        df.to_excel(path, index=False, engine="openpyxl")
    else:
        df.to_csv(path, index=False, encoding="utf-8-sig", sep=separator)
    return path


@app.command()
def profile(
    file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="CSV or Excel file.")],
    sheet: Annotated[
        str | None, typer.Option("--sheet", help="Sheet name for Excel files.")
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
    report: Annotated[
        Path | None, typer.Option("--report", help="Write a Markdown report here.")
    ] = None,
) -> None:
    """Show what is wrong with a file without changing it."""
    loaded = _load(file, sheet)
    result = profile_table(loaded.df)

    if as_json:
        typer.echo(_profile_json(result, loaded))
    else:
        _print_profile(result, loaded)

    if report is not None:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(profile_markdown(result, loaded), encoding="utf-8")
        console.print(f"[dim]Report: {report}[/dim]")


@app.command()
def clean(
    file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="CSV or Excel file.")],
    output: Annotated[
        Path | None, typer.Option("-o", "--output", help="Where to write the clean file.")
    ] = None,
    sheet: Annotated[
        str | None, typer.Option("--sheet", help="Sheet name for Excel files.")
    ] = None,
    report: Annotated[
        Path | None, typer.Option("--report", help="Write a Markdown report here.")
    ] = None,
    separator: Annotated[str, typer.Option("--sep", help="Separator for CSV output.")] = ",",
    dedupe: Annotated[
        bool, typer.Option("--dedupe/--no-dedupe", help="Remove exact duplicate rows.")
    ] = True,
    keep_empty: Annotated[
        bool, typer.Option("--keep-empty", help="Keep empty rows and columns.")
    ] = False,
    dayfirst: Annotated[
        bool, typer.Option("--dayfirst/--monthfirst", help="Read 03/04 as 3 April.")
    ] = True,
    strict: Annotated[
        bool,
        typer.Option("--strict", help="Do not convert a column if one value fails to parse."),
    ] = False,
) -> None:
    """Clean a file and write the result, plus a report of every change."""
    loaded = _load(file, sheet)
    result = clean_table(
        loaded.df,
        dayfirst=dayfirst,
        dedupe=dedupe,
        drop_empty=not keep_empty,
        strict=strict,
    )

    destination = output or file.with_name(f"{file.stem}_clean.csv")
    _write_frame(result.df, destination, separator)

    console.print(
        f"[bold]{loaded.path.name}[/bold] · "
        f"{result.before_rows} -> {result.rows} rows · "
        f"{result.before_columns} -> {result.columns} columns"
    )
    if result.changes:
        console.print(_changes_table(result))
    else:
        console.print("No changes were needed.")

    if result.unresolved:
        console.print(f"[yellow]{len(result.unresolved)} things need a decision:[/yellow]")
        console.print(_issues_table(result.unresolved))

    console.print(f"[green]Clean file:[/green] {destination}")

    if report is not None:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(clean_markdown(result, loaded, destination.name), encoding="utf-8")
        console.print(f"[green]Report:[/green] {report}")


@app.command()
def demo(
    directory: Annotated[Path, typer.Option("--out", help="Where to write the demo files.")] = Path(
        "demo"
    ),
) -> None:
    """Generate a messy file, clean it and show the report."""
    raw = write_sample(directory / "messy_clients.csv")
    loaded = read_table(raw)
    result_profile = profile_table(loaded.df)

    console.print("[bold]1. What is wrong[/bold]")
    _print_profile(result_profile, loaded)

    result = clean_table(loaded.df)
    clean_path = _write_frame(result.df, directory / "clean_clients.csv", ",")
    report_path = directory / "report.md"
    report_path.write_text(clean_markdown(result, loaded, clean_path.name), encoding="utf-8")

    console.print("\n[bold]2. What was changed[/bold]")
    console.print(
        f"{result.before_rows} -> {result.rows} rows · "
        f"{result.before_columns} -> {result.columns} columns"
    )
    console.print(_changes_table(result))

    if result.unresolved:
        console.print(f"\n[bold]3. Needs a decision[/bold] [dim]({len(result.unresolved)})[/dim]")
        console.print(_issues_table(result.unresolved))

    console.print(f"\n[green]Clean file:[/green] {clean_path}")
    console.print(f"[green]Report:[/green] {report_path}")


if __name__ == "__main__":
    app()
