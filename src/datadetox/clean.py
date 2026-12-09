"""Clean the table and keep a list of every change we make."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import pandas as pd

from .detect import (
    has_leading_zero,
    infer_decimal,
    infer_kind,
    looks_like_identifier,
    normalize_text,
    parse_bool,
    parse_date,
    parse_number,
)
from .profile import Issue, profile_table

ACTION_LABELS = {
    "rename_header": "rename header",
    "drop_column": "drop column",
    "drop_empty_rows": "drop empty rows",
    "strip_spaces": "trim spaces",
    "to_number": "convert to number",
    "to_date": "convert to date",
    "to_bool": "convert to boolean",
    "unify_values": "unify spellings",
    "drop_duplicates": "drop duplicates",
}


@dataclass(frozen=True)
class Change:
    action: str
    column: str | None
    rows: int
    detail: str

    @property
    def label(self) -> str:
        return ACTION_LABELS.get(self.action, self.action)


@dataclass
class CleanResult:
    df: pd.DataFrame
    changes: list[Change] = field(default_factory=list)
    unresolved: list[Issue] = field(default_factory=list)
    before_rows: int = 0
    before_columns: int = 0

    @property
    def rows(self) -> int:
        return int(self.df.shape[0])

    @property
    def columns(self) -> int:
        return int(self.df.shape[1])


def _unique_headers(df: pd.DataFrame) -> tuple[list[str], list[Change]]:
    changes: list[Change] = []
    names: list[str] = []
    seen: dict[str, int] = {}

    for index in range(df.shape[1]):
        raw = df.columns[index]
        name = normalize_text(str(raw)) or f"column_{index + 1}"
        key = name.casefold()
        count = seen.get(key, 0) + 1
        seen[key] = count
        if count > 1:
            name = f"{name}_{count}"
        if name != str(raw):
            changes.append(Change("rename_header", str(raw), 0, f"'{raw}' -> '{name}'"))
        names.append(name)
    return names, changes


def _is_text_like(dtype) -> bool:
    return pd.api.types.is_object_dtype(dtype) or isinstance(dtype, pd.StringDtype)


def _is_blank(value: object) -> bool:
    return not normalize_text(value)


def clean_table(
    df: pd.DataFrame,
    *,
    dayfirst: bool = True,
    dedupe: bool = True,
    drop_empty: bool = True,
    unify: bool = True,
    coerce: bool = True,
    strict: bool = False,
) -> CleanResult:
    """Clean a copy of the table and return it with the list of changes.

    The original df is never modified. With strict=True, a column is not
    converted if even one value cannot be read.
    """
    changes: list[Change] = []
    before_rows, before_columns = int(df.shape[0]), int(df.shape[1])

    work = df.copy()
    work.columns, header_changes = _unique_headers(work)
    changes.extend(header_changes)

    if drop_empty:
        keep = [
            index
            for index in range(work.shape[1])
            if any(not _is_blank(value) for value in work.iloc[:, index])
        ]
        if len(keep) != work.shape[1]:
            dropped = [work.columns[i] for i in range(work.shape[1]) if i not in keep]
            for name in dropped:
                changes.append(Change("drop_column", name, 0, "no values"))
            work = work.iloc[:, keep]

    for index in range(work.shape[1]):
        if not _is_text_like(work.dtypes.iloc[index]):
            continue
        series = work.iloc[:, index]
        cleaned = [normalize_text(value) for value in series]
        changed = sum(
            1 for raw, value in zip(series, cleaned, strict=False) if value and str(raw) != value
        )
        if changed:
            changes.append(
                Change(
                    "strip_spaces",
                    work.columns[index],
                    changed,
                    "leading, trailing or double spaces",
                )
            )
        work.isetitem(index, cleaned)

    if drop_empty:
        keep_rows = [
            any(not _is_blank(value) for value in row)
            for row in work.itertuples(index=False, name=None)
        ]
        dropped = len(keep_rows) - sum(keep_rows)
        if dropped:
            work = work[keep_rows].reset_index(drop=True)
            changes.append(Change("drop_empty_rows", None, dropped, "rows with no values"))

    if coerce:
        for index in range(work.shape[1]):
            _coerce_column(work, index, dayfirst=dayfirst, strict=strict, changes=changes)

    if unify:
        for index in range(work.shape[1]):
            if _is_text_like(work.dtypes.iloc[index]):
                _unify_column(work, index, changes=changes)

    if dedupe and len(work):
        deduplicated = work.drop_duplicates()
        removed = len(work) - len(deduplicated)
        if removed:
            work = deduplicated.reset_index(drop=True)
            changes.append(Change("drop_duplicates", None, removed, "exact duplicate rows"))

    unresolved = (
        [issue for issue in profile_table(work).reviews if issue.kind != "identifier"]
        if len(work)
        else []
    )
    return CleanResult(
        df=work,
        changes=changes,
        unresolved=unresolved,
        before_rows=before_rows,
        before_columns=before_columns,
    )


def _coerce_column(
    work: pd.DataFrame, index: int, *, dayfirst: bool, strict: bool, changes: list[Change]
) -> None:
    dtype = work.dtypes.iloc[index]
    # Skip columns that are already numbers/dates/bools, so cleaning twice
    # does not repeat the same change.
    if (
        pd.api.types.is_numeric_dtype(dtype)
        or pd.api.types.is_datetime64_any_dtype(dtype)
        or pd.api.types.is_bool_dtype(dtype)
    ):
        return

    name = work.columns[index]
    values = [normalize_text(value) for value in work.iloc[:, index]]
    filled = [value for value in values if value]
    if not filled:
        return

    decimal = infer_decimal(filled)
    kind = infer_kind(filled, decimal)

    if kind == "number":
        # Postal codes, phones and references must stay as text.
        if looks_like_identifier(name) or has_leading_zero(filled):
            return
        parsed = [parse_number(value, decimal) if value else None for value in values]
        failed = sum(
            1 for value, item in zip(values, parsed, strict=False) if value and item is None
        )
        if failed and strict:
            return
        series = pd.Series(parsed, index=work.index, dtype="float64")
        non_empty = series.dropna()
        if len(non_empty) and (non_empty % 1 == 0).all() and non_empty.abs().max() < 1e15:
            series = series.astype("Int64")
        detail = f"{len(filled) - failed} values parsed"
        if failed:
            detail += f", {failed} left empty"
        changes.append(Change("to_number", name, len(filled) - failed, detail))
        work.isetitem(index, series)
        return

    if kind == "date":
        parsed = [parse_date(value, dayfirst=dayfirst) if value else None for value in values]
        failed = sum(
            1 for value, item in zip(values, parsed, strict=False) if value and item is None
        )
        if failed and strict:
            return
        series = pd.to_datetime(pd.Series(parsed, index=work.index), errors="coerce")
        detail = f"{len(filled) - failed} values parsed"
        if failed:
            detail += f", {failed} left empty"
        changes.append(Change("to_date", name, len(filled) - failed, detail))
        work.isetitem(index, series)
        return

    if kind == "bool":
        parsed = [parse_bool(value) if value else None for value in values]
        failed = sum(
            1 for value, item in zip(values, parsed, strict=False) if value and item is None
        )
        if failed and strict:
            return
        changes.append(Change("to_bool", name, len(filled) - failed, "true/false"))
        work.isetitem(index, pd.array(parsed, dtype="boolean"))


def _unify_column(work: pd.DataFrame, index: int, *, changes: list[Change]) -> None:
    name = work.columns[index]
    values = [
        value if isinstance(value, str) else normalize_text(value) for value in work.iloc[:, index]
    ]
    filled = [value for value in values if value]
    if not filled or len(set(filled)) > 2000:
        return

    groups: dict[str, list[str]] = {}
    for value in filled:
        groups.setdefault(value.casefold(), []).append(value)

    mapping: dict[str, str] = {}
    examples: list[str] = []
    for variants in groups.values():
        distinct = list(dict.fromkeys(variants))
        if len(distinct) < 2:
            continue
        counter = Counter(variants)
        order = {value: position for position, value in enumerate(distinct)}
        canonical = max(counter, key=lambda value: (counter[value], -order[value]))
        for value in distinct:
            if value != canonical:
                mapping[value] = canonical
        examples.append(f"{len(distinct)} spellings of '{canonical}'")

    if not mapping:
        return

    unified = [mapping.get(value, value) for value in values]
    changed = sum(1 for before, after in zip(values, unified, strict=False) if before != after)
    detail = "; ".join(examples[:3])
    changes.append(Change("unify_values", name, changed, detail))
    work.isetitem(index, unified)
