# -*- coding: utf-8 -*-
"""清单→定额匹配基线：从 bill_quota_map 取 10 条，suggest() 非空且含真实定额编号的比例 ≥ 0.5。"""
from __future__ import annotations

import os
import sqlite3
from decimal import Decimal

from tools.engine.quota_match import suggest
from tools.model.project import BillItem

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "out", "sjms_quota.sqlite")


def _load_ten_gold() -> list[sqlite3.Row]:
    assert os.path.exists(DB), f"缺少定额库 {DB}"
    uri = "file:%s?mode=ro" % DB.replace("\\", "/")
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            'SELECT "记录号", "项目编码", "项目名称", "定额编号", "定额单位"'
            " FROM bill_quota_map ORDER BY \"记录号\" LIMIT 10"
        ).fetchall()
    finally:
        con.close()
    assert len(rows) == 10, "bill_quota_map 不足 10 条，实际 %d" % len(rows)
    return rows


def test_suggest_hits_true_quota_on_half_of_ten_gold():
    rows = _load_ten_gold()
    hits = 0
    empty = []
    for row in rows:
        bill = BillItem(
            code=row["项目编码"] or "",
            name=row["项目名称"] or "",
            feature="",
            unit="",
            qty=Decimal("0"),
            price=Decimal("0"),
            amount=Decimal("0"),
        )
        suggestions = suggest(bill, k=5)
        if not suggestions:
            empty.append("%s %s" % (bill.code, bill.name))
            continue
        nos = [item[0] for item in suggestions]
        if row["定额编号"] in nos:
            hits += 1
    assert not empty, "suggest() 对以下清单返回空: %s" % "; ".join(empty)
    rate = hits / len(rows)
    assert rate >= 0.5, "10 条金样本命中 %d/%d = %.2f < 0.5" % (hits, len(rows), rate)
