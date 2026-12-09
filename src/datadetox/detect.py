"""Helpers to read messy values.

Each function gets one raw value and returns the clean value, or None if it
cannot be read. They never throw an exception on bad input.
"""

from __future__ import annotations

import math
import re
import unicodedata
from datetime import date, datetime

CURRENCY_SYMBOLS = "€$£¥₹"
CURRENCY_CODES = ("EUR", "USD", "GBP", "MXN", "ARS", "COP", "CLP", "PEN", "CHF")
NUMBER_JUNK = {
    "",
    "-",
    "--",
    "—",
    "n/a",
    "na",
    "null",
    "none",
    "nan",
    "s/d",
    "s/n",
    "#n/a",
    "?",
}
TRUE_TOKENS = {"true", "yes", "y", "si", "sí", "verdadero", "verdadera"}
FALSE_TOKENS = {"false", "no", "n", "falso", "falsa"}
BOOL_TOKENS = TRUE_TOKENS | FALSE_TOKENS

_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff"), None)

_ES_MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

_ISO_FORMATS = ["%Y-%m-%d", "%Y/%m/%d"]
_DMY_FORMATS = ["%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y", "%d.%m.%y"]
_MDY_FORMATS = ["%m/%d/%Y", "%m-%d-%Y", "%m.%d.%Y", "%m/%d/%y", "%m-%d-%y", "%m.%d.%y"]

# A code or a phone number should stay as text. If we turn it into a number we
# can lose a leading zero (08001) or end up with 6.0012E+08 in Excel.
IDENTIFIER_HINTS = (
    "code",
    "ref",
    "id",
    "phone",
    "tel",
    "mobile",
    "postal",
    "zip",
    "cp",
    "nif",
    "cif",
    "nie",
    "dni",
    "iban",
    "account",
    "cuenta",
    "codigo",
    "código",
    "telefono",
    "teléfono",
    "movil",
    "móvil",
)


def normalize_text(value: object) -> str:
    """Remove extra spaces and hidden characters."""
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    # pandas has its own empty values. If we treat them as text, an empty
    # date becomes the string "NaT".
    if type(value).__name__ in {"NaTType", "NAType"}:
        return ""
    text = str(value).translate(_INVISIBLE)
    text = text.replace("\u00a0", " ")
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", " ", text).strip()


def looks_like_identifier(column: str) -> bool:
    lowered = normalize_text(column).lower()
    return any(hint in lowered for hint in IDENTIFIER_HINTS)


def _guess_decimal(text: str) -> str | None:
    if "," in text and "." in text:
        return "," if text.rfind(",") > text.rfind(".") else "."
    if "," in text:
        if re.fullmatch(r"\d{1,3}(?:,\d{3})+", text):
            return "."
        return ","
    if "." in text:
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", text):
            return ","
        return "."
    return None


def _digits(text: str, decimal: str) -> str | None:
    """Return "1234.56", or None if the separators do not make sense."""
    if decimal == ",":
        if "," in text:
            if text.count(",") != 1:
                return None
            integer, fraction = text.split(",")
            if not re.fullmatch(r"\d{1,3}(?:\.\d{3})*|\d+", integer):
                return None
            if not fraction.isdigit():
                return None
            return f"{integer.replace('.', '')}.{fraction}"
        if "." in text:
            if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", text):
                return text.replace(".", "")
            if re.fullmatch(r"\d+\.\d+", text):
                return text
            return None
        return text if text.isdigit() else None

    if "." in text:
        if text.count(".") != 1:
            return None
        integer, fraction = text.split(".")
        if not re.fullmatch(r"\d{1,3}(?:,\d{3})*|\d+", integer):
            return None
        if not fraction.isdigit():
            return None
        return f"{integer.replace(',', '')}.{fraction}"
    if "," in text:
        if re.fullmatch(r"\d{1,3}(?:,\d{3})+", text):
            return text.replace(",", "")
        if re.fullmatch(r"\d+,\d+", text):
            return text.replace(",", ".")
        return None
    return text if text.isdigit() else None


def parse_number(value: object, decimal: str | None = None) -> float | None:
    """Read a number written in any of the usual ways: 1.234,56 / $1,234.56 / (200,00)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else None

    text = normalize_text(value)
    if not text or text.lower() in NUMBER_JUNK:
        return None

    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1].strip()

    text = text.replace(" ", "").replace("'", "")
    for symbol in CURRENCY_SYMBOLS:
        text = text.replace(symbol, "")
    for code in CURRENCY_CODES:
        text = text.replace(code, "")
    text = text.replace("−", "-").replace("–", "-")

    if text.endswith("-"):
        negative = True
        text = text[:-1]
    if text.startswith("-"):
        negative = True
        text = text[1:]
    elif text.startswith("+"):
        text = text[1:]

    if not text or not re.fullmatch(r"[\d.,]+", text):
        return None

    if "," in text and "." in text:
        decimal = "," if text.rfind(",") > text.rfind(".") else "."
    elif decimal is None:
        decimal = _guess_decimal(text)

    digits = _digits(text, decimal or ".")
    if digits is None:
        return None
    try:
        number = float(digits)
    except ValueError:
        return None
    return -number if negative else number


def infer_decimal(values: list[str]) -> str | None:
    """Look at a whole column and guess which separator it uses for decimals."""
    comma = dot = 0
    for value in values:
        text = normalize_text(value)
        if not text or text.lower() in NUMBER_JUNK:
            continue
        if re.search(r"\d,\d{1,2}(?!\d)", text):
            comma += 1
        elif re.search(r"\d\.\d{1,2}(?!\d)", text):
            dot += 1
    if comma > dot:
        return ","
    if dot > comma:
        return "."
    return None


def _month_name_date(text: str) -> date | None:
    lowered = text.lower()
    match = re.fullmatch(r"(\d{1,2})\s*(?:de\s+)?([a-záéíóúñ]+)\s*(?:de\s+)?(\d{4})", lowered)
    if not match:
        return None
    day, month_name, year = match.groups()
    month = _ES_MONTHS.get(month_name)
    if month is None:
        return None
    try:
        return date(int(year), month, int(day))
    except ValueError:
        return None


def parse_date(value: object, dayfirst: bool = True) -> date | None:
    """Read the usual date formats, and also "1 de marzo de 2025"."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value

    text = normalize_text(value)
    if not text:
        return None

    named = _month_name_date(text)
    if named is not None:
        return named

    candidates = [text]
    if "T" in text:
        candidates.append(text.split("T")[0])
    if " " in text:
        candidates.append(text.split(" ")[0])

    formats = _ISO_FORMATS + (
        _DMY_FORMATS + _MDY_FORMATS if dayfirst else _MDY_FORMATS + _DMY_FORMATS
    )
    for candidate in candidates:
        for fmt in formats:
            try:
                parsed = datetime.strptime(candidate, fmt).date()
            except ValueError:
                continue
            if 1900 <= parsed.year <= 2100:
                return parsed
    return None


def parse_bool(value: object) -> bool | None:
    text = normalize_text(value).lower()
    if text in TRUE_TOKENS:
        return True
    if text in FALSE_TOKENS:
        return False
    return None


def parse_boolean_column(value: object) -> bool | None:
    """Same as parse_bool, but 1 and 0 also count as true and false."""
    text = normalize_text(value).lower()
    if text in {"1", "0"}:
        return text == "1"
    return parse_bool(text)


def infer_kind(values: list[str], decimal: str | None = None, min_ratio: float = 0.9) -> str:
    """Guess if a column has numbers, dates, true/false, text or nothing."""
    texts = [normalize_text(v) for v in values]
    texts = [text for text in texts if text and text.lower() not in NUMBER_JUNK]
    if not texts:
        return "empty"

    def ratio(parser) -> float:
        return sum(parser(text) is not None for text in texts) / len(texts)

    if ratio(lambda text: parse_number(text, decimal)) >= min_ratio:
        return "number"
    if ratio(lambda text: parse_date(text)) >= min_ratio:
        return "date"
    lowered = [text.lower() for text in texts]
    if all(token in BOOL_TOKENS for token in lowered) and any(token.isalpha() for token in lowered):
        return "bool"
    return "text"


def has_leading_zero(values: list[str]) -> bool:
    """Return True if the values look like codes, for example 08001 or 007."""
    for value in values:
        text = normalize_text(value)
        if len(text) > 1 and text[0] == "0" and text.isdigit():
            return True
    return False
