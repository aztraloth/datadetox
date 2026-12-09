"""Build the Markdown report that explains the cleaning."""

from __future__ import annotations

from .clean import CleanResult
from .io import Loaded
from .profile import Profile

ISSUE_HEADER = "| Column | Issue | Rows | Detail |\n| --- | --- | ---: | --- |"
CHANGE_HEADER = "| Action | Column | Rows | Detail |\n| --- | --- | ---: | --- |"


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _issue_row(column: str | None, label: str, count: int, detail: str) -> str:
    return f"| {_cell(column or '—')} | {label} | {count or ''} | {_cell(detail)} |"


def _change_row(label: str, column: str | None, count: int, detail: str) -> str:
    return f"| {label} | {_cell(column or '—')} | {count or ''} | {_cell(detail)} |"


def issues_rows(profile: Profile) -> list[str]:
    return [
        _issue_row(issue.column, issue.label, issue.count, issue.detail) for issue in profile.issues
    ]


def changes_rows(result: CleanResult) -> list[str]:
    return [
        _change_row(change.label, change.column, change.rows, change.detail)
        for change in result.changes
    ]


def _source(loaded: Loaded) -> str:
    parts = [loaded.kind.upper()]
    if loaded.encoding:
        parts.append(f"encoding {loaded.encoding}")
    if loaded.delimiter:
        parts.append(f"separator `{loaded.delimiter}`")
    if loaded.sheet:
        parts.append(f"sheet {loaded.sheet}")
    if loaded.merged_cells:
        parts.append(f"{loaded.merged_cells} merged cells filled")
    return " · ".join(parts)


def profile_markdown(profile: Profile, loaded: Loaded) -> str:
    """Return the profile of a file as a Markdown page."""
    lines = [
        f"# Data profile: {loaded.path.name}",
        "",
        f"**{profile.rows} rows x {profile.columns} columns** · {_source(loaded)}",
        "",
        "## Issues",
        "",
    ]
    if profile.issues:
        lines.append(ISSUE_HEADER)
        lines.extend(issues_rows(profile))
        lines.append("")
        lines.append(
            f"_{len(profile.fixable)} can be fixed automatically; "
            f"{len(profile.reviews)} need a decision._"
        )
    else:
        lines.append("Nothing to report: the table looks clean.")

    lines += ["", "## Columns", "", "| Column | Type | Filled | Missing | Distinct | Examples |"]
    lines.append("| --- | --- | ---: | ---: | ---: | --- |")
    for column in profile.columns_profile:
        examples = ", ".join(_cell(value) for value in column.examples)
        lines.append(
            f"| {_cell(column.name)} | {column.kind} | {column.filled} | "
            f"{column.missing} | {column.distinct} | {examples} |"
        )
    lines.append("")
    return "\n".join(lines)


def clean_markdown(result: CleanResult, loaded: Loaded, output_name: str) -> str:
    """Return the list of changes as a Markdown page."""
    lines = [
        f"# Cleaning report: {loaded.path.name}",
        "",
        f"Before: {result.before_rows} rows x {result.before_columns} columns  ",
        f"After: {result.rows} rows x {result.columns} columns  ",
        f"Output: {output_name}",
        "",
        "## Changes",
        "",
    ]
    if result.changes:
        lines.append(CHANGE_HEADER)
        lines.extend(changes_rows(result))
    else:
        lines.append("No changes were needed.")

    if result.unresolved:
        lines += ["", "## Needs a decision", "", ISSUE_HEADER]
        for issue in result.unresolved:
            lines.append(_issue_row(issue.column, issue.label, issue.count, issue.detail))

    lines.append("")
    return "\n".join(lines)
