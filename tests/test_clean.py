from __future__ import annotations

import pandas as pd
import pytest

from datadetox.clean import clean_table


def _actions(result) -> set[str]:
    return {change.action for change in result.changes}


def test_renames_headers_and_resolves_duplicates():
    df = pd.DataFrame([["a", "b"]], columns=[" Client ", "Client"])
    result = clean_table(df)

    assert list(result.df.columns) == ["Client", "Client_2"]
    assert "rename_header" in _actions(result)


def test_drops_empty_rows_and_columns():
    df = pd.DataFrame({"a": ["1", "", "2"], "empty": ["", "", ""]})
    result = clean_table(df)

    assert result.df.shape == (2, 1)
    assert {"drop_column", "drop_empty_rows"} <= _actions(result)


def test_keep_empty_preserves_rows_and_columns():
    df = pd.DataFrame({"a": ["1", "", "2"], "empty": ["", "", ""]})
    result = clean_table(df, drop_empty=False)

    assert result.df.shape == (3, 2)


def test_converts_numbers_and_leaves_unparsed_empty():
    df = pd.DataFrame({"Amount": ["1.234,56 €", "N/A", "99,90 €"]})
    result = clean_table(df)

    values = result.df["Amount"].tolist()
    assert values[0] == pytest.approx(1234.56)
    assert pd.isna(values[1])
    assert values[2] == pytest.approx(99.90)


def test_strict_mode_refuses_to_convert_a_column():
    df = pd.DataFrame({"Amount": ["10", "20", "N/A"]})
    result = clean_table(df, strict=True)

    assert result.df["Amount"].tolist() == ["10", "20", "N/A"]
    assert "to_number" not in _actions(result)


def test_converts_dates():
    df = pd.DataFrame({"Date": ["05/01/2025", "2025-02-03"]})
    result = clean_table(df)

    assert result.df["Date"].iloc[0] == pd.Timestamp("2025-01-05")
    assert result.df["Date"].iloc[1] == pd.Timestamp("2025-02-03")


def test_monthfirst_flag():
    df = pd.DataFrame({"Date": ["05/01/2025", "06/01/2025"]})
    result = clean_table(df, dayfirst=False)

    assert result.df["Date"].iloc[0] == pd.Timestamp("2025-05-01")


def test_unifies_spellings():
    df = pd.DataFrame({"Client": ["ACME", "acme", "ACME"]})
    result = clean_table(df, dedupe=False)

    assert result.df["Client"].tolist() == ["ACME", "ACME", "ACME"]
    assert "unify_values" in _actions(result)


def test_removes_duplicates_created_by_trimming():
    df = pd.DataFrame({"Client": [" ACME", "ACME"]})
    result = clean_table(df)

    assert result.rows == 1
    assert "drop_duplicates" in _actions(result)


def test_keeps_postal_codes_as_text():
    df = pd.DataFrame({"Postal code": ["08001", "28001"]})
    result = clean_table(df)

    assert result.df["Postal code"].tolist() == ["08001", "28001"]
    assert "to_number" not in _actions(result)


def test_keeps_identifier_columns_as_text():
    df = pd.DataFrame({"Phone": ["600123456", "610111111"]})
    result = clean_table(df)

    assert result.df["Phone"].tolist() == ["600123456", "610111111"]
    assert "to_number" not in _actions(result)


def test_converts_booleans():
    df = pd.DataFrame({"Active": ["sí", "no", "sí"]})
    result = clean_table(df, dedupe=False)

    assert result.df["Active"].tolist() == [True, False, True]
    assert "to_bool" in _actions(result)


def test_integers_do_not_gain_decimals():
    df = pd.DataFrame({"Units": ["1", "2", "3"]})
    result = clean_table(df)

    assert str(result.df["Units"].dtype) == "Int64"
    assert result.df["Units"].tolist() == [1, 2, 3]


def test_reports_before_and_after():
    df = pd.DataFrame({"a": ["1", "", "2"]})
    result = clean_table(df)

    assert (result.before_rows, result.rows) == (3, 2)
    assert (result.before_columns, result.columns) == (1, 1)


def test_does_not_modify_the_input():
    df = pd.DataFrame({" Client ": [" ACME "]})
    original = df.copy()
    clean_table(df)

    pd.testing.assert_frame_equal(df, original)


def test_cleaning_twice_reports_no_changes():
    df = pd.DataFrame(
        {
            " Client ": [" ACME ", "acme", "Beta SL"],
            "Date": ["05/01/2025", "2025-01-06", "07.02.2025"],
            "Amount": ["1.234,56 €", "99,90 €", "N/A"],
        }
    )
    first = clean_table(df)
    second = clean_table(first.df)

    assert first.changes
    assert second.changes == []


def test_unresolved_issues_are_returned():
    df = pd.DataFrame({"Amount": ["10", "20", "N/A"]})
    result = clean_table(df)

    assert any(issue.kind == "missing" for issue in result.unresolved)


def test_demo_data_cleans_into_a_tidy_table(tmp_path):
    from datadetox.io import read_table
    from datadetox.sample import write_sample

    path = write_sample(tmp_path / "messy.csv", count=40)
    loaded = read_table(path)
    result = clean_table(loaded.df)

    assert not result.df.duplicated().any()
    assert result.rows < loaded.df.shape[0]
    assert any(change.action == "to_date" for change in result.changes)
    assert any(change.action == "to_number" for change in result.changes)
