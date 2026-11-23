# -*- coding: utf-8 -*-
"""Phase 0 语料筛选：版本选择（spec §4.2）+ 专业轮转取满 limit（只读）。

消费 Task 3 `scan_book` 的 dict，产出可直接落 `corpus.tsv` 的选中书列表。

口径（来源：spec §4 / §4.2 + task-4-brief.md）：
  · `version_key(mtime, size, compile_date)` = `(compile_date or "", mtime, size)`，
    取**最大**者即该工程最新版本（①编制日期 → ②mtime → ③字节数）。
    ④仍并列 → **整组排除**并记 `version_ambiguous`（spec §4.2，用户 2026-11-22 确认的
    「编制日期 → mtime → 字节数 → 整组排除」）。
  · 工程名：去扩展名（`.xlsx/.xls/.xlsm/.xlsb`）与 `_xxxxxxxx` 副本后缀；
    `scan_book` 给的 `name` 优先（它已去扩展名），否则取 `path` 的 basename。
  · 排除（先于分组）：`priced == 0` / `errors` 非空 / `t04_total is None`。
  · 同工程多副本：版本最大的一本入选，其余进该书的 `superseded` 并各自记排除理由。
  · 专业分组：文件名关键字 → 建筑 / 装饰 / 安装 / 市政；无关键字归「其他」。
    关键字先取仓库既有分类器 `tools/engine/scale_nas_pairs.py::NAME_HINT` 的复合词
    （建筑工程/装饰工程/安装工程/市政工程/土建工程；土建归建筑组），再退化到单字
    关键字。该口径在 NAS 池（251 本）上复现 spec §4 实测分布：安装 27、市政 13、装饰 89。
  · 轮转取书：建筑 → 装饰 → 安装 → 市政 轮流各取一本，循环到取满 `limit`；
    四组取完仍不足 `limit` 时，用「其他」补足。**可用书不足 `limit` 时返回实际数量，
    不抛错**（brief 硬要求）。

**只读**：本模块只读文件字节算 sha256，不写库、不改文件、不装依赖。
"""
from __future__ import annotations

import hashlib
import os
import re

__all__ = ["version_key", "select", "evaluate", "project_name", "profession_of",
           "file_sha256"]

# 已知表格扩展名（只去这些，不做通用 splitext，避免误切工程名里的点）
_EXTS = (".xlsx", ".xls", ".xlsm", ".xlsb")
# 副本后缀 `_xxxxxxxx`（8 位十六进制，见 _tmp/nas_xlsx 实测命名）
_COPY_SUFFIX_RE = re.compile(r"_[0-9a-fA-F]{8}$")

# 专业轮转顺序（brief：建筑/装饰/安装/市政；「其他」只在最后补足）
_PROFESSION_ORDER = ("建筑", "装饰", "安装", "市政")
_OTHER = "其他"

# 关键字 → 专业组。复合词优先（与 tools/engine/scale_nas_pairs.py::NAME_HINT 同源），
# 单字关键字兜底。顺序即优先级。
_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("建筑工程", "建筑"),
    ("装饰工程", "装饰"),
    ("安装工程", "安装"),
    ("市政工程", "市政"),
    ("土建工程", "建筑"),
    ("建筑", "建筑"),
    ("装饰", "装饰"),
    ("安装", "安装"),
    ("市政", "市政"),
    ("土建", "建筑"),
)

_SHA_CHUNK = 1024 * 1024


def version_key(mtime: float, size: int, compile_date: str | None) -> tuple:
    """版本排序键：编制日期 → mtime → 字节数；取最大者即最新版本（spec §4.2）。"""
    return (str(compile_date or ""), float(mtime or 0.0), int(size or 0))


def project_name(book: dict) -> str:
    """工程名：去扩展名与 `_xxxxxxxx` 副本后缀。"""
    raw = book.get("name")
    if not raw:
        raw = os.path.basename(str(book.get("path") or ""))
    raw = os.path.basename(str(raw))
    low = raw.lower()
    for ext in _EXTS:
        if low.endswith(ext):
            raw = raw[: -len(ext)]
            break
    return _COPY_SUFFIX_RE.sub("", raw).strip()


def profession_of(book: dict) -> str:
    """专业组：按文件名关键字判定；无关键字归「其他」。"""
    name = project_name(book)
    for keyword, group in _KEYWORDS:
        if keyword in name:
            return group
    return _OTHER


def file_sha256(path, chunk_size: int = _SHA_CHUNK) -> str:
    """文件 sha256（流式读）；文件不存在/读不了返回空串（**不伪造哈希**）。"""
    if not path:
        return ""
    try:
        digest = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(chunk_size), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return ""


def _exclusion_reasons(book: dict) -> list[str]:
    """排除理由（可多项，按固定顺序拼接，便于两跑逐字节复现）。"""
    reasons: list[str] = []
    errors = book.get("errors") or []
    if errors:
        reasons.append("errors:" + "; ".join(str(e) for e in errors))
    if not book.get("priced"):
        reasons.append("priced=0")
    if book.get("t04_total") is None:
        reasons.append("t04_total=None")
    return reasons


def _book_key(book: dict) -> tuple:
    """版本键（组内排序用）。"""
    return version_key(book.get("mtime"), book.get("size"), book.get("compile_date"))


def _sort_members(members: list[dict]) -> list[dict]:
    """组内排序：版本键降序；版本键相同则 path 升序（两跑可复现）。"""
    ordered = sorted(members, key=lambda b: str(b.get("path") or ""))
    ordered.sort(key=_book_key, reverse=True)
    return ordered


def evaluate(books: list[dict]) -> list[dict]:
    """给**每本**书打标（与输入同序的副本，不改调用方的 dict）。

    每本都带：`usable` / `exclude_reason` / `project` / `profession` / `sha256` /
    `book_id` / `superseded`。**每本被排除的书都有非空 `exclude_reason`**：
    `errors:…` / `priced=0` / `t04_total=None` / `version_ambiguous:…` /
    `superseded:被 <path> 取代`。
    """
    items: list[dict] = []
    for book in books or []:
        item = dict(book)
        reasons = _exclusion_reasons(item)
        item["exclude_reason"] = "; ".join(reasons)
        item["usable"] = not reasons
        item["project"] = project_name(item)
        item["profession"] = profession_of(item)
        item["sha256"] = file_sha256(item.get("path"))
        item["book_id"] = f"{item['project']}_{item['sha256'][:8]}"
        item["superseded"] = []
        items.append(item)

    groups: dict[str, list[dict]] = {}
    for item in items:
        if item["usable"]:
            groups.setdefault(item["project"], []).append(item)

    for project in sorted(groups):
        members = _sort_members(groups[project])
        if len(members) >= 2 and _book_key(members[0]) == _book_key(members[1]):
            # spec §4.2 ④：版本键仍并列 → 整组排除并记 version_ambiguous
            for member in members:
                member["usable"] = False
                member["exclude_reason"] = "version_ambiguous:组内版本并列"
            continue
        winner = members[0]
        for loser in members[1:]:
            loser["usable"] = False
            loser["exclude_reason"] = f"superseded:被 {winner.get('path')} 取代"
            winner["superseded"].append(str(loser.get("path") or ""))
    return items


def select(books: list[dict], limit: int = 20) -> list[dict]:
    """挑书：先排除 → 同工程取版本最大 → 按专业轮转取满 `limit`。

    可用书不足 `limit` 时返回实际数量（**不抛错**）。
    """
    items = evaluate(books)
    buckets: dict[str, list[dict]] = {p: [] for p in _PROFESSION_ORDER}
    others: list[dict] = []
    for item in items:
        if not item["usable"]:
            continue
        if item["profession"] in buckets:
            buckets[item["profession"]].append(item)
        else:
            others.append(item)
    for group in buckets:
        buckets[group] = _sort_members(buckets[group])

    selected: list[dict] = []
    while len(selected) < limit:
        progressed = False
        for group in _PROFESSION_ORDER:
            if buckets[group]:
                selected.append(buckets[group].pop(0))
                progressed = True
                if len(selected) >= limit:
                    break
        if not progressed:
            break
    for item in _sort_members(others):
        if len(selected) >= limit:
            break
        selected.append(item)
    return selected
