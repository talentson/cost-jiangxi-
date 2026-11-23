# -*- coding: utf-8 -*-
"""Phase 1 Task 1 差异分桶回归（临时 sqlite，不碰真实库）。

口径（plan 2026-11-23 Task 1 + 用户 2026-11-23 修正）：五桶按顺序互斥
  HIT(|diff|<=0.01) → ROUNDING(<=0.02) → DATA(|diff/qty|/base<=0.001)
  → CALIBER(|diff|>max(0.02,|source|*0.001)) → BUG(其余)。
含「换」的行不再静默跳过：显式入表，bucket=CALIBER、base/calc/diff=None，
在 summarize 里单列 huan，不混进 comparable 五桶。
"""
from decimal import Decimal

import pytest

from tools.qa.recon.diff_classify import classify_row, classify_books, summarize

# 统一的 quota_row 元组：(lib, code, unit, base)
_Q = ("tj2005", "A1-1", "m2", "100")


# ------------------------------------------------------------------ 五个桶各一例


def test_classify_row_hit():
    got = classify_row(
        {"code": "A1-1", "unit": "m2", "qty": "1", "price": "100", "amount": "100"}, _Q)
    assert got["bucket"] == "HIT"
    assert got["calc"] == Decimal("100")
    assert got["source"] == Decimal("100")
    assert got["diff"] == Decimal("0")
    assert got["base"] == Decimal("100")
    assert set(got) == {"code", "unit", "qty", "base", "calc", "source", "diff",
                        "bucket", "note"}


def test_classify_row_rounding():
    # calc=100, source=100.015 → diff=-0.015：过 0.01 但 <=0.02
    got = classify_row(
        {"code": "A1-1", "unit": "m2", "qty": "1", "price": "100", "amount": "100.015"}, _Q)
    assert got["bucket"] == "ROUNDING"
    assert abs(got["diff"]) == Decimal("0.015")


def test_classify_row_data():
    # qty=10, calc=1000, source=1000.1 → diff=-0.1；
    # |diff/qty|/base = 0.01/100 = 0.0001 <= 0.001 → DATA（相对基价差口径；旧「≤2 分/单位」绝对阈值已作废）
    got = classify_row(
        {"code": "A1-1", "unit": "m2", "qty": "10", "price": "100", "amount": "1000.1"}, _Q)
    assert got["bucket"] == "DATA"
    assert (abs(got["diff"]) / got["qty"]) / got["base"] <= Decimal("0.001")


def test_classify_row_caliber():
    # base=200, qty=1 → calc=200；source=100 → diff=100 > max(0.02,0.1) → CALIBER
    got = classify_row(
        {"code": "A1-1", "unit": "m2", "qty": "1", "price": "200", "amount": "100"},
        ("tj2005", "A1-1", "m2", "200"))
    assert got["bucket"] == "CALIBER"
    assert abs(got["diff"]) > max(Decimal("0.02"), abs(got["source"]) * Decimal("0.001"))


def test_classify_row_data_real_anchor_high_base():
    """用户核过的 9 条 BUG 之一：base=3775.60 的 0.28 元/单位差仅 0.0074% → DATA。"""
    got = classify_row(
        {"code": "A1-203", "unit": "1000m3", "qty": "3.634",
         "price": "3775.6", "amount": "13719.51"},
        ("tj2005", "A1-203", "1000m3", "3775.60"))
    assert got["bucket"] == "DATA"
    assert got["diff"] == Decimal("1.0204")
    rel = (abs(got["diff"]) / got["qty"]) / got["base"]
    assert rel <= Decimal("0.001") and rel > Decimal("0.00007")


def test_classify_row_large_caliber_stays_caliber():
    """真正的大口径不符（源件金额远大于 base×qty）不能被新 DATA 规则吞掉。"""
    got = classify_row(
        {"code": "A9-9", "unit": "10m3", "qty": "13.176",
         "price": "1831.46", "amount": "28874.81"},
        ("tj2005", "A9-9", "10m3", "1831.46"))
    assert got["bucket"] == "CALIBER"
    assert (abs(got["diff"]) / got["qty"]) / got["base"] > Decimal("0.001")


def test_classify_row_bug_still_reachable_narrow_inconsistency():
    """规则仍可产出 BUG：构造 DATA 相对差刚过 0.1% 但 CALIBER 相对差未过的窄窗口。

    base=100000, qty=1, source=100100.05 → diff=-100.05；
    |diff/qty|/base = 0.0010005 > 0.001（不进 DATA）；
    |source|*0.001 = 100.10005 >= 100.05（不进 CALIBER）→ BUG。
    """
    got = classify_row(
        {"code": "X1-1", "unit": "m2", "qty": "1",
         "price": "100000", "amount": "100100.05"},
        ("tj2005", "X1-1", "m2", "100000"))
    assert got["bucket"] == "BUG"
    rel_data = (abs(got["diff"]) / got["qty"]) / got["base"]
    assert rel_data > Decimal("0.001")
    assert abs(got["diff"]) <= abs(got["source"]) * Decimal("0.001")


# ------------------------------------------------------------------ 计数守恒


def test_summarize_invariant():
    rows = [{"bucket": b} for b in ("HIT", "ROUNDING", "DATA", "CALIBER", "BUG")]
    got = summarize(rows)
    assert got == {"total": 5, "comparable": 5, "huan": 0,
                   "hit": 1, "rounding": 1, "data": 1, "caliber": 1, "bug": 1}
    assert got["total"] == got["comparable"] + got["huan"]
    assert got["comparable"] == sum(got[k] for k in
                                    ("hit", "rounding", "data", "caliber", "bug"))


def test_summarize_counts_huan_separately():
    """换行单列 huan，不混进 comparable 的五桶；两条恒等式都闭合。"""
    huan = {"bucket": "CALIBER", "base": None, "calc": None, "diff": None,
            "note": "换：未拆换算，Phase 2 按换算规则重算"}
    got = summarize([{"bucket": "HIT"}, huan, huan])
    assert got == {"total": 3, "comparable": 1, "huan": 2,
                   "hit": 1, "rounding": 0, "data": 0, "caliber": 0, "bug": 0}
    assert got["total"] == got["comparable"] + got["huan"]
    assert got["comparable"] == sum(got[k] for k in
                                    ("hit", "rounding", "data", "caliber", "bug"))


# ------------------------------------------------------------------ classify_books 过滤口径


def test_classify_books_filters_and_adds_book_id(tmp_path):
    import sqlite3
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 单位 text, 基价 text)")
    con.executemany("insert into quota values(?,?,?,?)", [
        ("tj2005", "A1-1", "m2", "100"),        # 唯一可比候选
        ("tj2005", "C3-1", "m2", "300"),        # 同号多价 → ambiguous
        ("tj2005", "C3-1", "m2", "999"),
        ("tj2005", "B2-1", "m3", "200"),        # 单位不符（源 m2）
    ])
    con.commit()
    con.close()
    books = [{
        "book_id": "BOOK#1",
        "rows": [
            {"code": "A1-1", "unit": "m2", "qty": "1", "price": "100", "amount": "100"},   # HIT
            {"code": "A1-1换", "unit": "m2", "qty": "1", "price": "100", "amount": "100"}, # 换→忽略
            {"code": "A1-1", "unit": "m2", "qty": "0", "price": "100", "amount": "100"},   # qty<=0→忽略
            {"code": "A1-1", "unit": "m2", "qty": "1", "price": "100", "amount": None},    # amount None→忽略
            {"code": "C3-1", "unit": "m2", "qty": "1", "price": "300", "amount": "300"},   # ambiguous→忽略
            {"code": "B2-1", "unit": "m2", "qty": "1", "price": "200", "amount": "200"},   # 单位不符→忽略
            {"code": "Z9-9", "unit": "m2", "qty": "1", "price": "1", "amount": "1"},       # miss→忽略
        ],
    }]
    got = classify_books(books, str(db))
    assert len(got) == 2  # 1 可比 + 1 换（换不再静默跳过）
    assert all(r["book_id"] == "BOOK#1" for r in got)
    assert [r["bucket"] for r in got] == ["HIT", "CALIBER"]
    assert got[0]["base"] == Decimal("100")
    huan = got[1]
    assert huan["code"] == "A1-1换"
    assert huan["base"] is None and huan["calc"] is None and huan["diff"] is None
    assert huan["note"] == "换：未拆换算，Phase 2 按换算规则重算"


def test_classify_books_huan_row_fields(tmp_path):
    """含「换」的行必须显式出现在结果里（CALIBER / base,calc,diff=None / 固定 note）。"""
    import sqlite3
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 单位 text, 基价 text)")
    con.execute("insert into quota values(?,?,?,?)", ("tj2005", "A1-1", "m2", "100"))
    con.commit()
    con.close()
    books = [{"book_id": "BOOK#H", "rows": [
        {"code": "A1-1换C30", "unit": "m2", "qty": "2", "price": "100", "amount": "999"},
    ]}]
    got = classify_books(books, str(db))
    assert len(got) == 1
    row = got[0]
    assert row["book_id"] == "BOOK#H"
    assert row["code"] == "A1-1换C30"
    assert row["qty"] == Decimal("2")
    assert row["source"] == Decimal("999")
    assert row["base"] is None and row["calc"] is None and row["diff"] is None
    assert row["bucket"] == "CALIBER"
    assert row["note"] == "换：未拆换算，Phase 2 按换算规则重算"
    assert summarize(got) == {"total": 1, "comparable": 0, "huan": 1,
                              "hit": 0, "rounding": 0, "data": 0,
                              "caliber": 0, "bug": 0}


def test_classify_books_comparable_matches_l1_baseline(tmp_path):
    """无漂移：classify_books 的可比行数恒等于 l1_baseline 的 comparable。"""
    import sqlite3
    from tools.qa.recon.baseline_metrics import l1_baseline
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 单位 text, 基价 text)")
    con.executemany("insert into quota values(?,?,?,?)", [
        ("tj2005", "A1-1", "m2", "100"),      # 唯一候选
        ("tj2005", "C3-1", "m2", "300"),      # 同号多价 → ambiguous
        ("tj2005", "C3-1", "m2", "999"),
        ("tj2005", "B2-1", "m3", "200"),      # 单位不符（源 m2）
        ("tj2005", "H1-1", "m2", "50"),
    ])
    con.commit()
    con.close()
    rows = [
        {"code": "A1-1", "unit": "m2", "qty": "1", "price": "100", "amount": "100"},     # HIT 可比
        {"code": "A1-1换", "unit": "m2", "qty": "1", "price": "100", "amount": "100"},   # 换
        {"code": "C3-1", "unit": "m2", "qty": "1", "price": "300", "amount": "300"},     # 歧义
        {"code": "B2-1", "unit": "m2", "qty": "1", "price": "200", "amount": "200"},     # 单位不符
        {"code": "Z9-9", "unit": "m2", "qty": "1", "price": "1", "amount": "1"},         # miss
        {"code": "H1-1", "unit": "m2", "qty": "0", "price": "50", "amount": "50"},       # no_qty
        {"code": "H1-1", "unit": "m2", "qty": "1", "price": "50", "amount": None},       # no_amount
        {"code": "H1-1", "unit": "m2", "qty": "1", "price": "50", "amount": "50.5"},     # 可比 diff
    ]
    got = classify_books([{"book_id": "BOOK#B", "rows": rows}], str(db))
    comparable = sum(1 for r in got if r["base"] is not None)
    baseline = l1_baseline(rows, str(db))
    assert comparable == baseline["comparable"] == 2
