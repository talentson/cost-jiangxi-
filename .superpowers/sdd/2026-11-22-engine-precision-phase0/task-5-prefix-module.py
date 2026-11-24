# -*- coding: utf-8 -*-
"""【Fix round 1 前的版本】仅用于复现 RED 证据，不参与生产调用。"""
from __future__ import annotations

import csv
import os
from decimal import Decimal

__all__ = ["COLUMNS", "write_tsv", "read_tsv", "to_text"]

COLUMNS: tuple[str, ...] = (
    "book_id",
    "path",
    "sha256",
    "family",
    "profession_block",
    "system_id",
    "system_source",
    "system_confidence",
    "rows",
    "t01_rows",
    "t09_rows",
    "t04_a",
    "t04_total",
    "priced",
    "usable",
    "exclude_reason",
)

_PROFESSION_FALLBACK = "profession"


def to_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float):
        text = repr(value)
        if "e" in text or "E" in text:
            return format(Decimal(text), "f")
        return text
    if isinstance(value, int):
        return str(value)
    if isinstance(value, (list, tuple)):
        return "; ".join(to_text(v) for v in value)
    if isinstance(value, dict):
        return "; ".join("%s=%s" % (k, to_text(v)) for k, v in value.items())
    return str(value)


def _cell(book: dict, column: str) -> str:
    value = book.get(column, None)
    if column == "rows":
        if isinstance(value, (list, tuple)):
            return str(len(value))
        return to_text(value)
    if column == "profession_block" and value is None:
        value = book.get(_PROFESSION_FALLBACK, None)
    return to_text(value)


def write_tsv(rows: list[dict], path: str) -> int:
    path = os.fspath(path)
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, delimiter="\t", lineterminator="\n")
        writer.writerow(COLUMNS)
        for book in rows or []:
            writer.writerow([_cell(book, col) for col in COLUMNS])
    return len(rows or [])


def read_tsv(path: str) -> list[dict]:
    path = os.fspath(path)
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        out: list[dict] = []
        for raw in reader:
            item = {k: ("" if v is None else str(v)) for k, v in raw.items() if k is not None}
            out.append(item)
    return out
