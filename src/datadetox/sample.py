"""Create a dirty example file so the demo has something to clean."""

from __future__ import annotations

import csv
import random
from pathlib import Path

CLIENTS = [
    "ACME",
    "Beta SL",
    "Gamma Ibérica",
    "Delta Suministros",
    "Epsilon Norte",
    "Zeta Sur",
    "Eta Industrial",
    "Theta Servicios",
    "Iota Comercial",
    "Kappa Distribución",
]

CITIES = ["Madrid", "Barcelona", "Sevilla", "Valencia", "Bilbao", "Málaga"]

HEADER = [" Client ", "Date", "Amount", " Units", "City", "Phone", "Reference", "Notes"]


def _variant(client: str, index: int) -> str:
    """Write the same client with a mistake a person would make."""
    if index % 17 == 0:
        return client.lower()
    if index % 23 == 0:
        return f" {client} "
    if index % 31 == 0:
        return client.replace(" ", "  ")
    return client


def _date_text(index: int) -> str:
    if index % 7 == 0:
        return f"2025-{1 + index % 12:02d}-{1 + index % 27:02d}"
    if index % 11 == 0:
        return f"{1 + index % 27:02d}.{1 + index % 12:02d}.2025"
    return f"{1 + index % 27:02d}/{1 + index % 12:02d}/2025"


def _amount_text(rng: random.Random, index: int, value: float) -> str:
    european = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if index % 9 == 0:
        return f"{value:.2f}"
    if index % 13 == 0:
        return f"${value:,.2f}"
    if index % 19 == 0:
        return f"({european})"
    return f"{european} €"


def build_rows(count: int = 160, seed: int = 7) -> list[list[str]]:
    rng = random.Random(seed)
    rows: list[list[str]] = []

    for index in range(count):
        client = _variant(CLIENTS[index % len(CLIENTS)], index)
        city = CITIES[index % len(CITIES)]
        if index % 29 == 0:
            client = client.replace("a", "\u00a0a", 1) if "a" in client else client
        amount = round(50 + rng.random() * 2500, 2)
        units = 1 + index % 40
        phone = (
            f"+34 6{index % 10}0-{100 + index % 900}-{100 + index % 900}"
            if index % 5 == 0
            else f"6{index % 10}0 {10 + index % 90} {10 + index % 90} 56"
        )
        reference = f"REF-{index + 1:03d}" if index % 8 else f" ref-{index + 1:03d} "
        rows.append(
            [
                client,
                _date_text(index),
                _amount_text(rng, index, amount),
                f" {units} " if index % 6 == 0 else str(units),
                city,
                phone,
                reference,
                "",
            ]
        )

    # Some cells that a person marked as unknown.
    for index in (4, 33, 77, 120):
        if index < len(rows):
            rows[index][1] = "N/A"
    for index in (11, 52, 91):
        if index < len(rows):
            rows[index][2] = "N/A"
    for index in (17, 63):
        if index < len(rows):
            rows[index][3] = "n/a"
    if len(rows) > 58:
        rows[58][1] = "1 de marzo de 2025"

    # Empty rows and repeated rows, like when an ERP exports the same data twice.
    for _ in range(3):
        rows.insert(rng.randrange(len(rows)), [""] * len(HEADER))
    for offset in (2, 19, 44, 61, 88, 102, 131, 149):
        if offset < len(rows):
            rows.append(list(rows[offset]))

    return rows


def write_sample(path: Path, count: int = 160, seed: int = 7) -> Path:
    """Save the example as a CSV with semicolons, using cp1252."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = build_rows(count=count, seed=seed)
    with path.open("w", encoding="cp1252", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(HEADER)
        writer.writerows(rows)
    return path
