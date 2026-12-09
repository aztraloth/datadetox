from __future__ import annotations

import pandas as pd
import pytest
from openpyxl import Workbook

from datadetox.io import read_table


def test_reads_bom_semicolon_and_accents(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text("\ufeffClient;City\nIbáñez;Málaga\n", encoding="utf-8-sig")
    loaded = read_table(path)

    assert loaded.encoding in {"utf-8-sig", "utf-8"}
    assert loaded.delimiter == ";"
    assert list(loaded.df.columns) == ["Client", "City"]
    assert loaded.df.iloc[0]["City"] == "Málaga"


def test_reads_cp1252_without_mojibake(tmp_path):
    path = tmp_path / "latin.csv"
    path.write_bytes("Nombre;Ciudad\nIbáñez;Málaga\n".encode("cp1252"))
    loaded = read_table(path)

    assert loaded.encoding == "cp1252"
    assert loaded.df.iloc[0]["Nombre"] == "Ibáñez"


def test_reads_tab_separated(tmp_path):
    path = tmp_path / "data.tsv"
    path.write_text("a\tb\n1\t2\n", encoding="utf-8")
    loaded = read_table(path)

    assert loaded.delimiter == "\t"
    assert list(loaded.df.columns) == ["a", "b"]


def test_skips_a_title_row_above_the_header(tmp_path):
    path = tmp_path / "export.csv"
    path.write_text("Sales report\nClient;Amount\nACME;10\n", encoding="utf-8")
    loaded = read_table(path)

    assert loaded.skipped_rows == 1
    assert list(loaded.df.columns) == ["Client", "Amount"]


def test_keeps_named_columns_even_when_empty(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text("a,b,c\n1,,x\n", encoding="utf-8")
    loaded = read_table(path)

    assert list(loaded.df.columns) == ["a", "b", "c"]
    assert set(loaded.df["b"]) == {""}


def test_keeps_leading_zeros(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text("Postal\n08001\n", encoding="utf-8")
    loaded = read_table(path)

    assert loaded.df.iloc[0]["Postal"] == "08001"


def _write_xlsx(path, rows, merges=()):
    book = Workbook()
    sheet = book.active
    for row in rows:
        sheet.append(row)
    for target in merges:
        sheet.merge_cells(target)
    book.save(path)


def test_reads_excel_and_fills_merged_cells(tmp_path):
    path = tmp_path / "data.xlsx"
    _write_xlsx(
        path,
        [["Client", "City"], ["ACME", "Madrid"], ["Beta", None], ["Gamma", None]],
        merges=["B2:B4"],
    )
    loaded = read_table(path)

    assert loaded.kind == "xlsx"
    assert loaded.merged_cells == 2
    assert list(loaded.df["City"]) == ["Madrid", "Madrid", "Madrid"]


def test_reads_a_named_sheet(tmp_path):
    path = tmp_path / "data.xlsx"
    book = Workbook()
    book.active.append(["Client"])
    book.active.append(["first"])
    second = book.create_sheet("2025")
    second.append(["Client"])
    second.append(["second"])
    book.save(path)

    loaded = read_table(path, sheet="2025")
    assert loaded.sheet == "2025"
    assert loaded.df.iloc[0]["Client"] == "second"


def test_unknown_sheet_is_an_error(tmp_path):
    path = tmp_path / "data.xlsx"
    _write_xlsx(path, [["Client"], ["ACME"]])
    with pytest.raises(ValueError):
        read_table(path, sheet="nope")


def test_unsupported_extension_is_an_error(tmp_path):
    path = tmp_path / "data.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        read_table(path)


def test_missing_file_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        read_table(tmp_path / "nope.csv")


def test_excel_numbers_become_plain_text(tmp_path):
    path = tmp_path / "data.xlsx"
    _write_xlsx(path, [["Postal", "Amount"], [8001, 12.5]])
    loaded = read_table(path)

    assert loaded.df.iloc[0]["Postal"] == "8001"
    assert loaded.df.iloc[0]["Amount"] == "12.5"
    assert isinstance(loaded.df, pd.DataFrame)
