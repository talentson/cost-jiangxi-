# -*- coding: utf-8 -*-
"""A 的舍入位置：2017 走「先舍再加」，与 2008 的「先加后舍」不一致（2026-11-20，Chief 抓到）。

现象（董钢结构 6 条，数量按定额单位系数折算）：
    库内逐行精确积合计 = 2,526.26504
      · q2(精确合计)          = 2,526.27      ← 2008 路径的口径（pricing.py:757 先加后舍）
      · Σ q2(基价×数量)       = 2,526.27      ← GB50500「合价保留两位、合计为合价之和」
      · Σ(q2 人工 + q2 材料 + q2 机械) = 2,526.26   ← 2017 现在实际得到的 A
位置：
    tools/engine/pricing.py:934  三费各自 q2 后存字段（报告行，这是对的）
    tools/engine/pricing.py:935  program_2017 拿**已舍入**的三费去求和 → 分部分项也带上这个偏离
    tools/web/v1_workbench.py:730-732  fee 里没有 "A" 键时用 labor+material+machine 兜底
                                       （2017 是中文字费键）→ 三个两位小数相加 = 2,526.26

本用例是**绊线**，不是判据：它把现状钉住。谁把口径改成子目级舍入，
这里会红，提示同步 02 §24.13 与所有 2017 金额锚；否则这个 0.01 会悄悄换口径。
"""
import sqlite3
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

DDL = """
CREATE TABLE official_quota_2017 (
    id INTEGER PRIMARY KEY,
    book_key TEXT NOT NULL, chapter TEXT, code TEXT NOT NULL, name TEXT, unit TEXT,
    unit_factor TEXT, base_price TEXT, labor TEXT, material TEXT, machine TEXT,
    other TEXT, src_page INTEGER, raw_line TEXT,
    parse_ok INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT '待核实'
);
"""

# (编号, 名称, 单位, 系数, 基价, 人工, 材料, 机械) —— 取自 out/gld_derived.sqlite 原值
ROWS = [
    ("1-134", "机械平整场地", "100m²", "100", "117.47", "7.23", None, "110.24"),
    ("1-54", "小型挖掘机挖槽坑土方 三类土", "10m³", "10", "100.11", "70.30", None, "29.81"),
    ("1-145", "机械碾压 填土 两遍", "10m2", "10", "74.14", "58.40", "0.51", "15.23"),
    ("1-63", "自卸汽车运土方 运距≤1km", "10m³", "10", "59.74", "2.21", None, "57.53"),
    ("5-127", "现浇构件带肋钢筋HRB400以内 直径(mm) ≤18", "t", "1",
     "3843.47", "556.75", "3212.92", "73.80"),
    ("5-221", "独立基础 组合钢模板 木支撑", "100m²", "100", "3295.32", "1682.41", "1611.00", "1.91"),
]
# (清单编码, 清单名, 单位, 清单量, 定额号, 定额量)
PAIRS = [
    ("010101001001", "平整场地", "m2", "480", "1-134", "4.8"),
    ("010101004001", "挖基坑土方", "m3", "15.68", "1-54", "1.568"),
    ("010103001001", "回填方", "m3", "12.8", "1-145", "1.28"),
    ("010103002001", "余方弃置", "m3", "2.88", "1-63", "0.288"),
    ("010515001001", "现浇构件钢筋", "t", "0.432", "5-127", "0.432"),
    ("011702001001", "基础", "m2", "1", "5-221", "0.01"),
]


def _db(path: Path) -> Path:
    con = sqlite3.connect(path)
    con.execute(DDL)
    con.executemany(
        "INSERT INTO official_quota_2017(book_key, code, name, unit, unit_factor,"
        " base_price, labor, material, machine, parse_ok, status)"
        " VALUES ('jx-2017-fangjian',?,?,?,?,?,?,?,?,1,'待核实')", ROWS)
    con.commit()
    con.close()
    return path


def _project() -> Project:
    bills = []
    for code, name, unit, qty, qno, qqty in PAIRS:
        b = BillItem(code=code, name=name, feature="", unit=unit,
                     qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
        row = next(r for r in ROWS if r[0] == qno)
        b.quotas.append(QuotaItem(no=qno, name=row[1], unit=row[2],
                                  qty=Decimal(qqty), price=Decimal("0"), amount=Decimal("0")))
        bills.append(b)
    return Project(name="董钢结构 6 条",
                   units=[Unit(name="u", sections=[Section(name="s", bills=bills)])])


def test_A_rounding_caliber_is_pinned(tmp_path):
    official = _db(tmp_path / "gld_derived.sqlite")
    r = price_project(_project(), system_id="jx-2013-2017", profession="建筑工程",
                      official_db_path=str(official))
    assert r.priced_quotas == 6, r.unpriced

    exact = sum(Decimal(row[4]) * Decimal(q) for row, q in
                ((row, pair[5]) for row in ROWS for pair in PAIRS if pair[4] == row[0]))
    q2 = lambda d: d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)   # noqa: E731
    sum_of_rows = sum(q2(Decimal(row[4]) * Decimal(q)) for row, q in
                      ((row, pair[5]) for row in ROWS for pair in PAIRS if pair[4] == row[0]))

    a_three = r.labor + r.material + r.machine       # 2017 现行口径：三费各自两位后相加
    assert exact == Decimal("2526.26504"), exact
    assert q2(exact) == Decimal("2526.27")
    assert sum_of_rows == Decimal("2526.27"), sum_of_rows
    assert a_three == Decimal("2526.26"), a_three    # ← 现状；改口径时这条会红
    assert q2(exact) - a_three == Decimal("0.01")    # 偏离量：6 条子目差 1 分
