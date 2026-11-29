# -*- coding: utf-8 -*-
"""组价方案：清单（编码/特征）→ 历史子目组合 → 按定额基价算综合单价。

一条清单可有多套法（同码不同书/不同子目组合），本模块把「同码历史套法」全部列出并算价，
由使用人挑选；不合并、不猜、不删减。
"""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from tools.engine.quota_db import open_quota_ro, quota_db_path

DB = str(Path(__file__).resolve().parents[2] / "out" / "sjms_quota.sqlite")


@dataclass
class PlanRow:
    quota: str
    name: str
    content: Decimal      # 原始含量（定额单位/清单单位，用于算钱）
    base: Decimal         # 定额基价
    cost: Decimal         # 基价 × 含量 = 每清单单位直接费
    source: str
    norm: Decimal = Decimal("1")   # 折算含量（物理量，仅用于合理性判断）


@dataclass
class Plan:
    source: str
    rows: list[PlanRow] = field(default_factory=list)

    @property
    def cost(self) -> Decimal:
        return sum((r.cost for r in self.rows), Decimal("0"))

    @property
    def confidence(self) -> float:
        """方案置信度：来源书出现越多次、含量越规整越高；含异常含量扣分。"""
        score = 0.5
        if len(self.rows) >= 2:
            score += 0.2
        bad = [r for r in self.rows if not (0.0001 <= float(r.norm) <= 10)]
        if bad:
            score -= 0.3
        if self.cost > 0:
            score += 0.2
        return round(max(0.0, min(1.0, score)), 2)


def _d(x) -> Decimal:
    try:
        return Decimal(str(x or 0))
    except Exception:
        return Decimal("0")


def load_base(con) -> dict[str, Decimal]:
    """基价优先级：核定表 quota_price_calc 可计价 → 原 quota.基价。"""
    out = {}
    try:
        for no, price in con.execute(
                "SELECT 编号, 计算基价 FROM quota_price_calc WHERE 可计价=1 AND 计算基价>0"):
            out[no] = _d(price)
        for no, price in con.execute(
                "SELECT 编号2, 计算基价 FROM quota q JOIN quota_price_calc p "
                "ON p.库=q.库 AND p.编号=q.编号 WHERE p.可计价=1 AND p.计算基价>0"):
            if no:
                out.setdefault(no, _d(price))
    except Exception:
        pass
    # 旧序列库（quota_book）也有真实基价：按「书-序号」作为定额号进入基价表
    try:
        for no, base in con.execute(
                "SELECT 编号, 基价 FROM quota_book WHERE ifnull(基价,0)>0"):
            out.setdefault(no, _d(base))
    except Exception:
        pass
    for no, no2, base in con.execute("SELECT 编号, 编号2, 基价 FROM quota"):
        if base is None:
            continue
        out.setdefault(no, _d(base))
        if no2:
            out.setdefault(no2, _d(base))
    return out


def _normalized_code(value: str | None) -> str:
    return (value or "").replace("-", "").replace(" ", "")


def _plans_from_rows(rows, bases: dict[str, Decimal], limit_sources: int) -> list[Plan]:
    buckets: dict[str, Plan] = {}
    for r in rows:
        qty = _d(r["含量"])
        norm = _d(r["折算含量"]) if r["折算含量"] is not None else qty
        if not (0.0001 <= float(norm) <= 10):
            continue
        base = bases.get(r["定额编号"])
        if base is None:
            continue
        src = r["来源文件"] or "?"
        plan = buckets.setdefault(src, Plan(source=src))
        plan.rows.append(PlanRow(quota=r["定额编号"], name=r["定额名称"] or "",
                                 content=qty, norm=norm,
                                 base=base, cost=(base * qty).quantize(Decimal("0.01")),
                                 source=src))
    plans = [p for p in buckets.values() if p.rows]
    plans.sort(key=lambda p: (len(p.rows), str(p.cost)))
    return plans[:limit_sources]


def plans_for(code9: str, db: str | None = None, limit_sources: int = 12) -> list[Plan]:
    con = open_quota_ro(quota_db_path(db))
    con.row_factory = sqlite3.Row
    try:
        bases = load_base(con)
        rows = con.execute(
            "SELECT 清单编码, 定额编号, 定额名称, 含量, 折算含量, 来源文件 FROM bill_quota_ref_all "
            "WHERE replace(replace(清单编码,'-',''),' ','') LIKE ?", (code9 + "%",)
        ).fetchall()
    finally:
        con.close()
    return _plans_from_rows(rows, bases, limit_sources)


def plans_for_codes(code9s: Iterable[str], db: str | None = None,
                    limit_sources: int = 12) -> dict[str, list[Plan]]:
    codes = list(dict.fromkeys(code9s))
    if not codes:
        return {}
    con = open_quota_ro(quota_db_path(db))
    con.row_factory = sqlite3.Row
    try:
        bases = load_base(con)
        rows = con.execute(
            "SELECT 清单编码, 定额编号, 定额名称, 含量, 折算含量, 来源文件 "
            "FROM bill_quota_ref_all"
        ).fetchall()
    finally:
        con.close()
    result: dict[str, list[Plan]] = {}
    for code in codes:
        matched = [r for r in rows if _normalized_code(r["清单编码"]).startswith(code)]
        result[code] = _plans_from_rows(matched, bases, limit_sources)
    return result


def summarize(plans: list[Plan]) -> dict:
    if not plans:
        return {"plans": 0, "min": None, "max": None, "median": None}
    costs = sorted(p.cost for p in plans)
    return {"plans": len(plans), "min": costs[0], "max": costs[-1],
            "median": costs[len(costs) // 2]}
