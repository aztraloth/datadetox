"""Look for problems in a table. This file does not change any data."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

import pandas as pd

from .detect import (
    has_leading_zero,
    infer_decimal,
    infer_kind,
    looks_like_identifier,
    normalize_text,
    parse_date,
    parse_number,
)

FIX = "fix"
REVIEW = "review"

LABELS = {
    "header_spaces": "header needs cleaning",
    "header_duplicate": "duplicate header",
    "empty_column": "empty column",
    "empty_rows": "empty rows",
    "duplicate_rows": "duplicate rows",
    "missing": "missing values",
    "whitespace": "extra spaces",
    "invisible": "invisible characters",
    "case_variants": "spelling variants",
    "number_as_text": "numbers stored as text",
    "date_as_text": "dates stored as text",
    "bool_as_text": "booleans stored as text",
    "mixed_types": "mixed types",
    "outliers": "outliers",
    "constant": "constant column",
    "leading_zeros": "leading zeros",
    "identifier": "identifier kept as text",
}

_PLAIN_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class Issue:
    kind: str
    column: str | None
    count: int
    severity: str
    detail: str

    @property
    def label(self) -> str:
        return LABELS.get(self.kind, self.kind)


@dataclass
class ColumnProfile:
    name: str
    kind: str
    filled: int
    missing: int
    distinct: int
    examples: list[str] = field(default_factory=list)


@dataclass
class Profile:
    rows: int
    columns: int
    columns_profile: list[ColumnProfile]
    issues: list[Issue]

    @property
    def fixable(self) -> list[Issue]:
        return [issue for issue in self.issues if issue.severity == FIX]

    @property
    def reviews(self) -> list[Issue]:
        return [issue for issue in self.issues if issue.severity == REVIEW]


def _example(values: list[str], limit: int = 40) -> str:
    text = values[0] if values else ""
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _case_variants(values: list[str]) -> tuple[int, str] | None:
    """Find the same value written in different ways (ACME, acme, Acme)."""
    groups: dict[str, list[str]] = {}
    for value in values:
        groups.setdefault(value.casefold(), []).append(value)

    changed = 0
    examples: list[str] = []
    for variants in groups.values():
        distinct = list(dict.fromkeys(variants))
        if len(distinct) < 2:
            continue
        counter = Counter(variants)
        order = {value: position for position, value in enumerate(distinct)}
        canonical = max(counter, key=lambda value: (counter[value], -order[value]))
        changed += sum(1 for value in variants if value != canonical)
        examples.append(", ".join(distinct))

    if not changed:
        return None
    return changed, "; ".join(examples[:2])


def _outliers(numbers: list[float]) -> tuple[int, float, float] | None:
    if len(numbers) < 8:
        return None
    series = pd.Series(numbers)
    q1, q3 = series.quantile(0.25), series.quantile(0.75)
    spread = q3 - q1
    low, high = q1 - 1.5 * spread, q3 + 1.5 * spread
    outside = int(((series < low) | (series > high)).sum())
    if not outside:
        return None
    return outside, float(series.min()), float(series.max())


def profile_table(df: pd.DataFrame) -> Profile:
    """Count rows and columns and return a list of all the problems found."""
    rows = int(df.shape[0])
    issues: list[Issue] = []

    texts = df.astype(object).map(normalize_text)
    blank_rows = int((texts == "").all(axis=1).sum()) if rows else 0
    duplicates = int(texts.duplicated().sum()) if rows else 0

    names = [normalize_text(str(column)) for column in df.columns]
    for original, name in zip(df.columns, names, strict=False):
        if str(original) != name:
            issues.append(
                Issue(
                    "header_spaces",
                    str(original),
                    0,
                    FIX,
                    f"rename to '{name}'" if name else "column has no name",
                )
            )

    counts: dict[str, int] = {}
    for name in names:
        counts[name] = counts.get(name, 0) + 1
    for name, count in counts.items():
        if count > 1:
            issues.append(
                Issue(
                    "header_duplicate",
                    name or "(empty)",
                    count,
                    FIX,
                    f"{count} columns share this name",
                )
            )

    if blank_rows:
        issues.append(Issue("empty_rows", None, blank_rows, FIX, "rows with no values"))
    if duplicates:
        issues.append(Issue("duplicate_rows", None, duplicates, FIX, "exact duplicate rows"))

    columns_profile: list[ColumnProfile] = []
    for index in range(df.shape[1]):
        name = names[index]
        raw_values = list(df.iloc[:, index])
        values = [normalize_text(value) for value in raw_values]
        filled = [value for value in values if value]
        missing = len(values) - len(filled)
        distinct = len(set(filled))
        decimal = infer_decimal(filled)
        kind = infer_kind(filled, decimal)
        identifier = looks_like_identifier(name)

        if identifier:
            issues.append(
                Issue(
                    "identifier",
                    name,
                    len(filled),
                    REVIEW,
                    "column name suggests an identifier, so values stay as text",
                )
            )
            if kind in {"number", "date"}:
                kind = "text"

        columns_profile.append(
            ColumnProfile(
                name=name,
                kind=kind,
                filled=len(filled),
                missing=missing,
                distinct=distinct,
                examples=list(dict.fromkeys(filled))[:3],
            )
        )

        if not filled:
            issues.append(Issue("empty_column", name, 0, FIX, "no values at all"))
            continue

        spaced = sum(
            1 for raw, value in zip(raw_values, values, strict=False) if value and str(raw) != value
        )
        if spaced:
            issues.append(
                Issue("whitespace", name, spaced, FIX, "leading, trailing or double spaces")
            )

        invisible = sum(
            1
            for raw in raw_values
            if isinstance(raw, str)
            and any(mark in raw for mark in ("\u00a0", "\u200b", "\ufeff", "\t"))
        )
        if invisible:
            issues.append(
                Issue("invisible", name, invisible, FIX, "non-breaking spaces or hidden characters")
            )

        if 0 < missing < rows:
            share = missing / rows
            issues.append(
                Issue("missing", name, missing, REVIEW, f"{share:.0%} of the rows are empty")
            )

        if kind == "number":
            parsed_pairs = [(value, parse_number(value, decimal)) for value in filled]
            unparsed = [value for value, number in parsed_pairs if number is None]
            decorated = [
                value
                for value, number in parsed_pairs
                if number is not None and not _PLAIN_NUMBER.fullmatch(value)
            ]
            if decorated:
                issues.append(
                    Issue(
                        "number_as_text",
                        name,
                        len(decorated),
                        FIX,
                        f"{len(decorated)} numbers with symbols or separators, like "
                        f"'{_example([decorated[0]])}'",
                    )
                )
            if unparsed:
                issues.append(
                    Issue(
                        "mixed_types",
                        name,
                        len(unparsed),
                        REVIEW,
                        f"{len(unparsed)} values are not numbers, like '{_example([unparsed[0]])}'",
                    )
                )
            if has_leading_zero(filled):
                issues.append(
                    Issue(
                        "leading_zeros",
                        name,
                        sum(1 for v in filled if len(v) > 1 and v.startswith("0")),
                        REVIEW,
                        "values start with 0 (postal codes or codes?)",
                    )
                )
            numbers = [
                value for value in (parse_number(v, decimal) for v in filled) if value is not None
            ]
            found = _outliers(numbers)
            if found:
                outside, low, high = found
                issues.append(
                    Issue(
                        "outliers",
                        name,
                        outside,
                        REVIEW,
                        f"{outside} values far from the rest of the column (1.5x IQR)",
                    )
                )

        elif kind == "date":
            iso = sum(1 for value in filled if _ISO_DATE.fullmatch(value))
            if iso < len(filled):
                example = next(value for value in filled if not _ISO_DATE.fullmatch(value))
                issues.append(
                    Issue(
                        "date_as_text",
                        name,
                        len(filled) - iso,
                        FIX,
                        f"{len(filled) - iso} dates in local format, like '{_example([example])}'",
                    )
                )
            unparsed = [value for value in filled if parse_date(value) is None]
            if unparsed:
                issues.append(
                    Issue(
                        "mixed_types",
                        name,
                        len(unparsed),
                        REVIEW,
                        f"{len(unparsed)} values are not dates, like '{_example([unparsed[0]])}'",
                    )
                )

        elif kind == "bool":
            issues.append(
                Issue("bool_as_text", name, len(filled), FIX, "yes/no or true/false text")
            )

        elif kind == "text":
            variants = _case_variants(filled)
            if variants:
                affected, spellings = variants
                issues.append(
                    Issue(
                        "case_variants",
                        name,
                        affected,
                        FIX,
                        f"{affected} rows spell the same value differently: {spellings}",
                    )
                )
            numbers = sum(1 for value in filled if parse_number(value, decimal) is not None)
            dates = sum(1 for value in filled if parse_date(value) is not None)
            hits = max(numbers, dates)
            if not identifier and distinct > 1 and len(filled) >= 4 and hits / len(filled) >= 0.5:
                what = "numbers" if numbers >= dates else "dates"
                issues.append(
                    Issue(
                        "mixed_types",
                        name,
                        len(filled) - hits,
                        REVIEW,
                        f"{hits} of {len(filled)} values look like {what}",
                    )
                )

        if distinct == 1 and kind != "empty":
            issues.append(
                Issue("constant", name, len(filled), REVIEW, f"every row is '{_example(filled)}'")
            )

    issues.sort(key=lambda issue: (issue.severity != FIX, issue.column or "", -issue.count))
    return Profile(
        rows=rows, columns=int(df.shape[1]), columns_profile=columns_profile, issues=issues
    )
