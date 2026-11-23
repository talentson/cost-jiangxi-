# -*- coding: utf-8 -*-
"""Phase 0 语料清单落盘：`corpus.tsv` 写/读（spec §4 字段表）。

消费 Task 4 `select()` 的输出（一本一个 dict），按 spec §4 的固定列顺序投影成
`corpus.tsv`；Task 8 的报告与 Task 7 的两跑一致门禁都用 `read_tsv` 读回。

口径（来源：spec §4 + task-5-brief.md + 评审 Fix round 1）：
  · 列顺序固定 = `COLUMNS`（表头第一行），**不排序**：排序是调用方的责任
    （Task 7 按 `book_id` 排），保证两跑逐字节相同。
  · `rows` 列写的是**明细行数**（`len(book["rows"])`）：`scan_book` 的 `rows` 是
    明细行 **list**，直接落盘会变成整个 list 的 repr（task-4-report.md §11.1）。
  · `t01_rows` / `t09_rows` / `priced` 是整数，原样落。
  · `profession_block` 取 `profession_block`（若调用方直接给了），否则回退到
    Task 4 的 `profession`（`建筑/装饰/安装/市政/其他`）。
  · 缺列补**空串**（`""`），不写 `None`、不写 0 充数。
  · 编码 UTF-8 **无 BOM**，分隔符 `\t`，行尾 `\n`（两跑逐字节可比）。
  · 字段里若含 `\t`/`\n`，由 `csv` 的最小引号规则转义，`read_tsv` 可原样读回。
  · **空行不是数据行**：`read_tsv` 跳过物理空行与「字段全空」的行（与 `csv.DictReader`
    的旧行为一致），不产生「全空 dict」的伪数据行。

**体系三列的显式标签**（spec §4 规则 6：无法判定即「待核实」，不默认任何一套；
评审 Critical 1：三列**不得留空**）：
  · `system_id` 缺/空 → `system_id="待核实"`、
    `system_source="未判定（Phase 0 无注释来源）"`、`system_confidence="待核实"`。
    （没有 id 就没有体系判定，也就没有「判定的来源」可标。）
  · `system_id` 有值 → 该 id 原样落；`system_source` 缺/空 → `"未标注"`；
    `system_confidence` 缺/空 → `"待核实"`。
    **有 id 就绝不允许来源/置信度是空串。**
  · 本模块**只序列化**，不替调用方判定体系：判定与来源由调用方给，缺了才落上面的标签。

**数值口径**（评审 Important 2）：
  · 金额字段（`t04_a` / `t04_total`）**预期是 `Decimal`**（引擎全程用 Decimal，
    避免二进制尾数噪声）；float 只是兜底。
  · 有限 `Decimal` → `format(v, "f")`：定点、`Decimal("1E+2")` → `"100"`、
    `Decimal("1000.00")` → `"1000.00"`（保原小数位）、**不出科学计数法**。
  · 有限 float → `format(Decimal(str(v)), "f")`（先转十进制字符串再进 Decimal，
    避免 `repr` 的二进制尾数与指数记法）。
  · 非有限值（`Decimal("NaN")` / `Decimal("Infinity")` / `float("nan")` /
    `float("inf")`）→ **空串**：这类值没有可落盘的金额语义，不写 `NaN`/`Infinity`
    冒充金额。
  · 布尔（`usable`）落 `true` / `false`。

**只读/写边界**：本模块只写调用方指定的那一个 TSV 文件，不写库、不改语料、不装依赖。
"""
from __future__ import annotations

import csv
import math
import os
from decimal import Decimal

__all__ = ["COLUMNS", "write_tsv", "read_tsv", "to_text"]

# spec §4 语料清单字段（顺序固定，表头即此顺序）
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

# `profession_block` 的回退来源（Task 4 的 `select` 产出 `profession`）
_PROFESSION_FALLBACK = "profession"

# 体系三列的显式标签（spec §4 规则 6）
_SYSTEM_UNDETERMINED = "待核实"
_SYSTEM_NO_SOURCE = "未判定（Phase 0 无注释来源）"
_SYSTEM_UNNOTED = "未标注"


def to_text(value) -> str:
    """单元格取值 → 文本（**无 BOM、无科学计数法、非有限值不落盘**）。

    `None` → `""`；bool → `true`/`false`；有限 `Decimal`/float → 定点小数；
    非有限 `Decimal`/float → `""`；int → 十进制；list/tuple/dict → 分号拼接
    （不丢信息）；其余 → `str()`。
    """
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        if not value.is_finite():
            return ""                     # NaN / ±Infinity：没有可落盘的金额语义
        return format(value, "f")
    if isinstance(value, float):
        if not math.isfinite(value):
            return ""                     # NaN / ±inf
        return format(Decimal(str(value)), "f")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, (list, tuple)):
        return "; ".join(to_text(v) for v in value)
    if isinstance(value, dict):
        return "; ".join("%s=%s" % (k, to_text(v)) for k, v in value.items())
    return str(value)


def _text_or_none(value) -> str | None:
    """取值 → 非空文本；空（`None` / `""` / 非有限值）返回 `None`。"""
    text = to_text(value)
    return text if text else None


def _system_cells(book: dict) -> dict[str, str]:
    """体系三列的落盘值（**永不为空串**，spec §4 规则 6 + 评审 Critical 1）。

    · `system_id` 缺/空 → `待核实` / `未判定（Phase 0 无注释来源）` / `待核实`；
    · `system_id` 有值 → id 原样，来源缺 → `未标注`，置信度缺 → `待核实`。
    """
    system_id = _text_or_none(book.get("system_id"))
    if not system_id:
        return {
            "system_id": _SYSTEM_UNDETERMINED,
            "system_source": _SYSTEM_NO_SOURCE,
            "system_confidence": _SYSTEM_UNDETERMINED,
        }
    return {
        "system_id": system_id,
        "system_source": _text_or_none(book.get("system_source")) or _SYSTEM_UNNOTED,
        "system_confidence": _text_or_none(book.get("system_confidence")) or _SYSTEM_UNDETERMINED,
    }


def _cell(book: dict, column: str, system: dict[str, str]) -> str:
    """取一列的文本值：`rows` 走行数、缺列补空串、其余按 `to_text`。"""
    if column in system:
        return system[column]
    value = book.get(column, None)
    if column == "rows":
        # scan_book 的 `rows` 是明细行 list → 落行数；已是数字则原样落
        if isinstance(value, (list, tuple)):
            return str(len(value))
        return to_text(value)
    if column == "profession_block" and value is None:
        value = book.get(_PROFESSION_FALLBACK, None)
    return to_text(value)


def write_tsv(rows: list[dict], path: str) -> int:
    """写 `corpus.tsv`（UTF-8 无 BOM / `\\t` 分隔 / `\\n` 行尾 / 表头第一行）。

    `rows` 是 Task 4 `select()` 的输出（一本一个 dict）。**不排序**（调用方负责）。
    返回写入的**数据行数**（不含表头）。
    """
    path = os.fspath(path)
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, delimiter="\t", lineterminator="\n")
        writer.writerow(COLUMNS)
        for book in rows or []:
            system = _system_cells(book)
            writer.writerow([_cell(book, col, system) for col in COLUMNS])
    return len(rows or [])


def _is_blank_row(raw: list[str]) -> bool:
    """整行为空（空 list，或所有字段都是空串）→ **不是数据行**。

    `csv.DictReader` 会跳过物理空行；Fix round 1 换成 `csv.reader` 后不跳，
    会给清单添一条「全空 dict」的伪数据行。本函数把该行为**改回去**
    （并额外跳过「字段全空」的行）。
    """
    if not raw:
        return True
    return all(cell == "" for cell in raw)


def read_tsv(path: str, strict: bool = False) -> list[dict]:
    """读回 `corpus.tsv` → `list[dict]`（值均为字符串，缺列补 `""`）。

    · 用 `utf-8-sig` 读：既能吃无 BOM 的文件，也能吃别处拷来的带 BOM 文件，
      免得第一列名带 `﻿` 前缀。
    · 短行（列数不足）→ 缺的列补 `""`；多余列丢弃；不抛错。
    · **空行不是数据行**：物理空行、以及所有字段都是空串的行，一律跳过
      （与 `csv.DictReader` 的旧行为一致，不产生伪数据行）。
    · `strict=True` 时校验表头**必须逐项等于 `COLUMNS`**，否则抛 `ValueError`
      （给 Task 7/8 用的强校验入口；默认 `strict=False` 行为不变）。
      表头取**首个非空行**，其后的空行仍按数据行跳过。
    """
    path = os.fspath(path)
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh, delimiter="\t")
        header: list[str] = []
        for raw in reader:
            if _is_blank_row(raw):
                continue                      # 表头前的空行：跳过
            header = list(raw)
            break
        if strict and header != list(COLUMNS):
            raise ValueError(
                "表头与 COLUMNS 不一致：期望 %r，实际 %r" % (list(COLUMNS), list(header))
            )
        out: list[dict] = []
        for raw in reader:
            if _is_blank_row(raw):
                continue                      # 空行不是数据行
            item: dict[str, str] = {}
            for idx, col in enumerate(header):
                item[col] = raw[idx] if idx < len(raw) else ""
            out.append(item)
    return out
