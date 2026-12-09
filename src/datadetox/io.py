"""Read CSV and Excel files as text, so numbers and codes are not changed."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from .detect import normalize_text

ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
DELIMITERS = (";", ",", "\t", "|")


@dataclass
class Loaded:
    """The table and some details about how it was read."""

    df: pd.DataFrame
    path: Path
    kind: str
    encoding: str | None = None
    delimiter: str | None = None
    sheet: str | None = None
    merged_cells: int = 0
    skipped_rows: int = 0
    notes: list[str] = field(default_factory=list)


def _decode(raw: bytes) -> tuple[str, str]:
    for encoding in ENCODINGS:
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace"), "latin-1"


def _sniff_delimiter(text: str) -> str:
    sample = "\n".join(line for line in text.splitlines()[:30] if line.strip())
    try:
        return csv.Sniffer().sniff(sample, delimiters="".join(DELIMITERS)).delimiter
    except csv.Error:
        pass

    best, best_score = ",", -1.0
    for candidate in DELIMITERS:
        counts = [line.count(candidate) for line in sample.splitlines()]
        if not counts or max(counts) == 0:
            continue
        score = sum(counts) / len(counts)
        if score > best_score:
            best, best_score = candidate, score
    return best


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return repr(value)
    return str(value)


def _pad(grid: list[list[str]]) -> list[list[str]]:
    width = max((len(row) for row in grid), default=0)
    return [row + [""] * (width - len(row)) for row in grid]


def _frame_from_grid(grid: list[list[str]]) -> tuple[pd.DataFrame, int]:
    """Build a DataFrame from a grid of text, using the first real row as header."""
    grid = [row for row in grid]
    while grid and all(not normalize_text(cell) for cell in grid[-1]):
        grid.pop()
    if not grid:
        return pd.DataFrame(), 0

    grid = _pad(grid)
    header_at = next(
        (index for index, row in enumerate(grid) if sum(1 for c in row if normalize_text(c)) >= 2),
        0,
    )
    header = grid[header_at]
    body = grid[header_at + 1 :]

    # Keep every column that has a name, even if all its values are empty.
    # The cleaner will report it and drop it.
    keep = [index for index, name in enumerate(header) if normalize_text(name)]
    if not keep:
        return pd.DataFrame(), header_at

    columns = [normalize_text(header[index]) or f"column_{index + 1}" for index in keep]
    # Keep duplicate names here. pandas can handle them by position, and the
    # cleaner renames them in the first step.
    records = [[row[index] for index in keep] for row in body]
    frame = pd.DataFrame(records, columns=columns, dtype=object)
    return frame, header_at


def _read_csv(path: Path) -> Loaded:
    raw = path.read_bytes()
    text, encoding = _decode(raw)
    delimiter = _sniff_delimiter(text)

    grid = [row for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)]
    frame, header_at = _frame_from_grid(grid)

    return Loaded(
        df=frame,
        path=path,
        kind="csv",
        encoding=encoding,
        delimiter=delimiter,
        skipped_rows=header_at,
    )


def _read_excel(path: Path, sheet: int | str) -> Loaded:
    book = load_workbook(path, data_only=True)
    if isinstance(sheet, str):
        if sheet not in book.sheetnames:
            raise ValueError(f"sheet {sheet!r} not found; available: {book.sheetnames}")
        worksheet = book[sheet]
        sheet_name = sheet
    else:
        worksheet = book.worksheets[sheet]
        sheet_name = worksheet.title

    grid: list[list[str]] = []
    for row in worksheet.iter_rows():
        grid.append([_cell_text(cell.value) for cell in row])

    merged = 0
    for merged_range in worksheet.merged_cells.ranges:
        top = worksheet.cell(row=merged_range.min_row, column=merged_range.min_col).value
        text = _cell_text(top)
        if not text:
            continue
        for row in range(merged_range.min_row - 1, merged_range.max_row):
            for column in range(merged_range.min_col - 1, merged_range.max_col):
                if row < len(grid) and column < len(grid[row]):
                    if row == merged_range.min_row - 1 and column == merged_range.min_col - 1:
                        continue
                    if not grid[row][column]:
                        grid[row][column] = text
                        merged += 1

    frame, header_at = _frame_from_grid(grid)
    return Loaded(
        df=frame,
        path=path,
        kind="xlsx",
        sheet=sheet_name,
        merged_cells=merged,
        skipped_rows=header_at,
    )


def read_table(path: Path | str, sheet: int | str = 0) -> Loaded:
    """Read a .csv or .xlsx file. All cells come back as text."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)

    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xlsm"}:
        return _read_excel(path, sheet)
    if suffix in {".csv", ".txt", ".tsv"}:
        return _read_csv(path)
    raise ValueError(f"unsupported file type: {suffix or '(none)'}")
