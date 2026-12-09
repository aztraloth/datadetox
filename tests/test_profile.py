from __future__ import annotations

import pandas as pd

from datadetox.profile import profile_table


def _kinds(df: pd.DataFrame) -> set[str]:
    return {issue.kind for issue in profile_table(df).issues}


def test_reports_shape():
    df = pd.DataFrame({"a": ["1", "2", "3"]})
    profile = profile_table(df)
    assert (profile.rows, profile.columns) == (3, 1)


def test_detects_duplicate_rows():
    df = pd.DataFrame({"a": ["x", "x", "y"]})
    profile = profile_table(df)
    issue = next(issue for issue in profile.issues if issue.kind == "duplicate_rows")
    assert issue.count == 1
    assert issue.severity == "fix"


def test_ignores_duplicates_created_by_spaces():
    df = pd.DataFrame({"a": ["x", " x"]})
    assert "duplicate_rows" in _kinds(df)


def test_detects_empty_rows_and_columns():
    df = pd.DataFrame({"a": ["1", "", "2"], "b": ["", "", ""]})
    kinds = _kinds(df)
    assert {"empty_rows", "empty_column"} <= kinds


def test_detects_extra_spaces():
    df = pd.DataFrame({"a": [" ACME ", "ACME"]})
    issue = next(issue for issue in profile_table(df).issues if issue.kind == "whitespace")
    assert issue.count == 1


def test_detects_invisible_characters():
    df = pd.DataFrame({"a": ["AC\u00a0ME", "Beta"]})
    assert "invisible" in _kinds(df)


def test_detects_spelling_variants_with_the_same_rule_as_the_cleaner():
    df = pd.DataFrame({"Client": ["ACME", "acme", "ACME"]})
    issue = next(issue for issue in profile_table(df).issues if issue.kind == "case_variants")
    assert issue.count == 1
    assert "ACME" in issue.detail and "acme" in issue.detail


def test_detects_numbers_stored_as_text():
    df = pd.DataFrame({"Amount": ["1.234,56 €", "99,90 €"]})
    issue = next(issue for issue in profile_table(df).issues if issue.kind == "number_as_text")
    assert issue.count == 2


def test_detects_dates_stored_as_text():
    df = pd.DataFrame({"Date": ["05/01/2025", "2025-02-03"]})
    issue = next(issue for issue in profile_table(df).issues if issue.kind == "date_as_text")
    assert issue.count == 1


def test_detects_missing_values_as_review():
    df = pd.DataFrame({"a": ["1", "", "2"]})
    issue = next(issue for issue in profile_table(df).issues if issue.kind == "missing")
    assert issue.severity == "review"


def test_detects_outliers():
    df = pd.DataFrame(
        {"a": [str(value) for value in [10, 11, 12, 11, 10, 12, 11, 10, 12, 10, 500]]}
    )
    issue = next(issue for issue in profile_table(df).issues if issue.kind == "outliers")
    assert issue.count == 1


def test_detects_constant_columns():
    df = pd.DataFrame({"a": ["x", "x", "x"]})
    assert "constant" in _kinds(df)


def test_identifier_columns_are_text_not_numbers():
    df = pd.DataFrame({"Phone": ["600 12 34 56", "610 11 11 56"]})
    profile = profile_table(df)
    kinds = {issue.kind for issue in profile.issues}
    assert "identifier" in kinds
    assert "mixed_types" not in kinds
    assert profile.columns_profile[0].kind == "text"


def test_detects_header_problems():
    df = pd.DataFrame([["a", "b"]], columns=[" Client ", "Client"])
    kinds = _kinds(df)
    assert {"header_spaces", "header_duplicate"} <= kinds


def test_clean_table_has_nothing_fixable():
    df = pd.DataFrame(
        {
            "Client": ["ACME", "Beta"],
            "Date": ["2025-01-01", "2025-01-02"],
            "Amount": ["10", "20"],
        }
    )
    assert profile_table(df).fixable == []


def test_mixed_types_are_flagged_for_review():
    df = pd.DataFrame({"a": ["1", "2", "3", "ACME", "Beta"]})
    assert "mixed_types" in _kinds(df)
