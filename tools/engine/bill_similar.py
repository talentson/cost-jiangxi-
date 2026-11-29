# -*- coding: utf-8 -*-
"""相似清单检索：同码/同专业历史清单（GBQ 工程 + 参考库）→ 供无子目时的人工参考。

只给「像哪些历史清单」，不给价；命中多项时按相似度排序。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from tools.engine.quota_db import open_quota_ro, quota_db_path

DB = str(Path(__file__).resolve().parents[2] / "out" / "sjms_quota.sqlite")

try:
    from rapidfuzz import fuzz as _fuzz
except Exception:  # 离线缺库时退化为同码命中
    _fuzz = None


@dataclass
class SimilarBill:
    code: str
    name: str
    feature: str
    unit: str
    source: str
    score: float


def _rows(con):
    out = []
    for r in con.execute(
            "SELECT 清单编码, 名称, 项目特征, 单位, 工程名 FROM gbq_project_boq"):
        out.append((r[0], r[1] or "", r[2] or "", r[3] or "", "GBQ工程:" + (r[4] or "")))
    for r in con.execute("SELECT 清单编码, 定额名称, 项目特征, '', 来源文件 FROM bill_quota_ref_all"):
        out.append((r[0], r[1] or "", r[2] or "", r[3] or "", str(r[4] or "")))
    return out


_CACHE: list[tuple] | None = None


def clear_cache() -> None:
    """清空行缓存（测试或数据重建后调用）。"""
    global _CACHE
    _CACHE = None


def _load() -> list[tuple]:
    global _CACHE
    path = quota_db_path()
    if _CACHE is None:
        con = open_quota_ro(path)
        try:
            _CACHE = _rows(con)
        finally:
            con.close()
    return _CACHE


def similar_bills(code: str, name: str = "", feature: str = "", k: int = 5) -> list[SimilarBill]:
    rows = _load()
    key = "".join(ch for ch in str(code) if ch.isdigit())[:9]
    text = (name + " " + feature).strip()
    scored: list[SimilarBill] = []
    for rcode, rname, rfeat, runit, src in rows:
        rkey = "".join(ch for ch in str(rcode) if ch.isdigit())[:9]
        same = 1.0 if (key and rkey == key) else (0.15 if (key and rkey[:2] == key[:2]) else 0.0)
        sim = 0.0
        if text and _fuzz is not None:
            sim = max(_fuzz.partial_ratio(text, rfeat or rname) / 100.0,
                      0.6 * _fuzz.partial_ratio(text, rname) / 100.0)
        score = same + sim
        if score <= 0.2:
            continue
        scored.append(SimilarBill(rcode, rname, rfeat, runit, src, round(score, 2)))
    scored.sort(key=lambda s: -s.score)
    seen, out = set(), []
    for s in scored:
        k2 = (s.code, s.feature[:30])
        if k2 in seen:
            continue
        seen.add(k2)
        out.append(s)
        if len(out) >= k:
            break
    return out
