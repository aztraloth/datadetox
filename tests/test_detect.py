from __future__ import annotations

from datetime import date, datetime

import pytest

from datadetox.detect import (
    has_leading_zero,
    infer_decimal,
    infer_kind,
    looks_like_identifier,
    normalize_text,
    parse_bool,
    parse_boolean_column,
    parse_date,
    parse_number,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.234,56", 1234.56),
        ("1234,56", 1234.56),
        ("1,234.56", 1234.56),
        ("$1,234.56", 1234.56),
        ("1.234,56 €", 1234.56),
        ("€ 1.234,56", 1234.56),
        ("EUR 1.234,56", 1234.56),
        ("(200,00)", -200.0),
        ("-45,5", -45.5),
        ("45,5-", -45.5),
        ("1 234,56", 1234.56),
        ("1'234.56", 1234.56),
        ("12", 12.0),
        ("0,5", 0.5),
        ("12.50", 12.5),
    ],
)
def test_parse_number_accepts_real_world_values(raw, expected):
    assert parse_number(raw) == pytest.approx(expected)


@pytest.mark.parametrize("raw", ["", "-", "N/A", "n/a", "null", "None", "abc", "12.3.4", "1,2,3"])
def test_parse_number_refuses_junk_or_impossible_shapes(raw):
    assert parse_number(raw) is None


def test_parse_number_uses_the_last_separator_as_decimal():
    assert parse_number("1,234.56") == pytest.approx(1234.56)
    assert parse_number("1.234,56") == pytest.approx(1234.56)


def test_parse_number_honours_a_column_hint():
    assert parse_number("1.234", decimal=",") == pytest.approx(1234.0)
    assert parse_number("1.234", decimal=".") == pytest.approx(1.234)


def test_parse_number_keeps_python_numbers():
    assert parse_number(12.5) == 12.5
    assert parse_number(True) is None


def test_infer_decimal_finds_the_column_convention():
    assert infer_decimal(["1.234,56", "99,90"]) == ","
    assert infer_decimal(["1,234.56", "99.90"]) == "."
    assert infer_decimal(["12", "13"]) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("05/01/2025", date(2025, 1, 5)),
        ("2025-01-05", date(2025, 1, 5)),
        ("07.02.2025", date(2025, 2, 7)),
        ("5/1/25", date(2025, 1, 5)),
        ("2025-01-05T10:33:00", date(2025, 1, 5)),
        ("2025-01-05 10:33:00", date(2025, 1, 5)),
        ("1 de marzo de 2025", date(2025, 3, 1)),
        ("12 de diciembre de 2024", date(2024, 12, 12)),
    ],
)
def test_parse_date_accepts_common_formats(raw, expected):
    assert parse_date(raw) == expected


def test_parse_date_respects_dayfirst():
    assert parse_date("05/01/2025", dayfirst=True) == date(2025, 1, 5)
    assert parse_date("05/01/2025", dayfirst=False) == date(2025, 5, 1)


@pytest.mark.parametrize("raw", ["", "N/A", "31/02/2025", "2025-13-01", "not a date"])
def test_parse_date_refuses_impossible_dates(raw):
    assert parse_date(raw) is None


def test_parse_date_passes_through_python_dates():
    assert parse_date(date(2025, 1, 5)) == date(2025, 1, 5)
    assert parse_date(datetime(2025, 1, 5, 10, 30)) == date(2025, 1, 5)


def test_parse_bool_and_boolean_column():
    assert parse_bool("Sí") is True
    assert parse_bool("no") is False
    assert parse_bool("1") is None
    assert parse_boolean_column("1") is True
    assert parse_boolean_column("0") is False


def test_normalize_text_removes_invisible_characters():
    assert normalize_text("  Acme\u00a0  SL ") == "Acme SL"
    assert normalize_text("a\u200bb") == "ab"
    assert normalize_text(None) == ""
    assert normalize_text(float("nan")) == ""


def test_normalize_text_treats_pandas_na_as_empty():
    import pandas as pd

    assert normalize_text(pd.NaT) == ""
    assert normalize_text(pd.NA) == ""


def test_infer_kind_detects_the_dominant_type():
    assert infer_kind(["1.234,56 €", "99,90 €", "12"]) == "number"
    assert infer_kind(["05/01/2025", "2025-02-03"]) == "date"
    assert infer_kind(["sí", "no", "sí"]) == "bool"
    assert infer_kind(["ACME", "Beta SL"]) == "text"
    assert infer_kind([]) == "empty"
    assert infer_kind(["1", "2", "ACME", "Beta"]) == "text"


def test_identifier_hints_and_leading_zeros():
    assert looks_like_identifier("Código postal")
    assert looks_like_identifier("Phone")
    assert not looks_like_identifier("Amount")
    assert has_leading_zero(["08001", "28001"])
    assert not has_leading_zero(["8001", "28001"])
