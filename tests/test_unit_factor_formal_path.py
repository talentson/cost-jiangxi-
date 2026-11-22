# -*- coding: utf-8 -*-
"""T-20261122-002：正式组价路径 `price_project` 的单位系数口径。

实测口径（2026-11-22，与阶段 4 门禁锚一致）：
    导入侧  QuotaItem.qty = 清单量 × 表-09 含量 = **定额单位量**
    引擎侧  A = Σ(定额基价 × QuotaItem.qty)，**不再除单位系数**
    单位系数只在导入侧折算一次：含量 = 1/系数 时，定额量 = 清单量 ÷ 系数。

两条门禁锚（不取自引擎）：
    董钢结构 6 条（jx-2013-2017）A = 2,526.265 ± 0.01
    19#楼室外钢梯（jx-2013-2004）A = 19,928.70，差 0.00

每个用例同时跑「正确量」与「再除一次系数」两种输入：
    正确量必须落在锚上；二次相除必须明显偏离。
    这样一旦有人把 ÷单位系数 加回引擎，第一条断言就会红——本判据能抓住回潮。
"""
import os
import sqlite3
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pytest

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

ROOT = Path(__file__).resolve().parents[1]
DB_QUOTA = ROOT / "out" / "sjms_quota.sqlite"
XLS19 = ROOT / "samples" / "导出" / "gbq_all" / "19#楼室外钢梯" / "19#楼室外钢梯.xls"

Q2 = lambda d: d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)  # noqa: E731

# ---------------------------------------------------------------- 2017 锚（董钢结构 6 条）
# 取自 out/gld_derived.sqlite 的 official_quota_2017 原值（parse_ok=1）。
DDL = """
CREATE TABLE official_quota_2017 (
    id INTEGER PRIMARY KEY,
    book_key TEXT NOT NULL, chapter TEXT, code TEXT NOT NULL, name TEXT, unit TEXT,
    unit_factor TEXT, base_price TEXT, labor TEXT, material TEXT, machine TEXT,
    other TEXT, src_page INTEGER, raw_line TEXT,
    parse_ok INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT '待核实'
);
"""
ROWS = [
    ("1-134", "机械平整场地", "100m²", "100", "117.47", "7.23", None, "110.24"),
    ("1-54", "小型挖掘机挖槽坑土方 三类土", "10m³", "10", "100.11", "70.30", None, "29.81"),
    ("1-145", "机械碾压 填土 两遍", "10m2", "10", "74.14", "58.40", "0.51", "15.23"),
    ("1-63", "自卸汽车运土方 运距≤1km", "10m³", "10", "59.74", "2.21", None, "57.53"),
    ("5-127", "现浇构件带肋钢筋HRB400以内 直径(mm) ≤18", "t", "1",
     "3843.47", "556.75", "3212.92", "73.80"),
    ("5-221", "独立基础 组合钢模板 木支撑", "100m²", "100", "3295.32", "1682.41", "1611.00", "1.91"),
]
# (清单编码, 清单名, 单位, 清单量, 定额号)
PAIRS = [
    ("010101001001", "平整场地", "m2", "480", "1-134"),
    ("010101004001", "挖基坑土方", "m3", "15.68", "1-54"),
    ("010103001001", "回填方", "m3", "12.8", "1-145"),
    ("010103002001", "余方弃置", "m3", "2.88", "1-63"),
    ("010515001001", "现浇构件钢筋", "t", "0.432", "5-127"),
    ("011702001001", "基础", "m2", "1", "5-221"),
]
ANCHOR_2017 = Decimal("2526.265")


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


def _project_2017(divide_again: bool = False) -> Project:
    bills = []
    for code, name, unit, bqty, qno in PAIRS:
        row = next(r for r in ROWS if r[0] == qno)
        factor = Decimal(row[3])
        qty = Decimal(bqty) / factor            # 定额单位量 = 清单量 ÷ 单位系数
        if divide_again:
            qty = qty / factor                  # 模拟「二次相除」的错法
        b = BillItem(code=code, name=name, feature="", unit=unit,
                     qty=Decimal(bqty), price=Decimal("0"), amount=Decimal("0"))
        b.quotas.append(QuotaItem(no=qno, name=row[1], unit=row[2],
                                  qty=qty, price=Decimal("0"), amount=Decimal("0")))
        bills.append(b)
    return Project(name="董钢结构 6 条",
                   units=[Unit(name="u", sections=[Section(name="s", bills=bills)])])


def test_2017_anchor_holds_and_double_division_is_rejected(tmp_path):
    """正确量（定额单位量）落在 2,526.265±0.01；再除一次系数必须明显偏离。"""
    official = _db(tmp_path / "gld_derived.sqlite")

    ok = price_project(_project_2017(), system_id="jx-2013-2017", profession="建筑工程",
                       official_db_path=str(official))
    assert ok.priced_quotas == 6, ok.unpriced
    got = ok.labor + ok.material + ok.machine
    assert abs(got - ANCHOR_2017) <= Decimal("0.01"), \
        "正确量必须落在门禁锚 2,526.265±0.01：实得 %s" % got

    bad = price_project(_project_2017(divide_again=True), system_id="jx-2013-2017",
                        profession="建筑工程", official_db_path=str(official))
    wrong = bad.labor + bad.material + bad.machine
    assert wrong != got, "二次相除必须改变金额，否则本判据抓不住回潮"
    assert abs(wrong - ANCHOR_2017) > Decimal("1"), \
        "二次相除应偏离锚（实得 %s），却仍在容差内——判据失效" % wrong


# ---------------------------------------------------------------- 2004 锚（19#楼室外钢梯）
pytestmark_db = pytest.mark.skipif(
    not (DB_QUOTA.is_file() and XLS19.is_file()),
    reason="缺 out/sjms_quota.sqlite 或 19#楼导出件")


def _project_19(divide_again: bool = False) -> tuple[Project, int]:
    from tools.import_.gbq_source import attach_quotas_from_source, load_source_project

    proj = load_source_project(str(XLS19))
    attached = attach_quotas_from_source(proj, str(XLS19))
    if divide_again:
        from tools.engine import quota_lib
        for unit in proj.units:
            for section in unit.sections:
                for bill in section.bills:
                    for q in bill.quotas:
                        info = quota_lib.lookup(q.no)
                        factor = Decimal(str(info["unit_factor"] or 1)) if info else Decimal("1")
                        q.qty = q.qty / factor
    return proj, attached


@pytestmark_db
def test_2004_anchor_holds_and_double_division_is_rejected():
    """19#楼 jx-2013-2004：A = 19,928.70（差 0.00）；再除一次系数必须偏离。"""
    proj, attached = _project_19()
    assert attached == 6, attached
    ok = price_project(proj, system_id="jx-2013-2004",
                       profession="金属结构制作安装工程")
    assert ok.priced_quotas == 6, ok.unpriced
    assert ok.fee["A"] == Decimal("19928.70"), ok.fee["A"]

    proj2, _ = _project_19(divide_again=True)
    bad = price_project(proj2, system_id="jx-2013-2004",
                        profession="金属结构制作安装工程")
    assert bad.fee["A"] != ok.fee["A"], "二次相除必须改变金额"
    assert abs(bad.fee["A"] - Decimal("19928.70")) > Decimal("100"), \
        "二次相除应明显偏离锚：实得 %s" % bad.fee["A"]


@pytestmark_db
def test_attach_sets_quota_qty_to_quota_unit_quantity():
    """挂接语义：QuotaItem.qty = 清单量 × 表-09 含量 = 定额单位量（引擎不再折算）。"""
    proj, attached = _project_19()
    assert attached == 6, attached
    got = {}
    for unit in proj.units:
        for section in unit.sections:
            for bill in section.bills:
                for q in bill.quotas:
                    got[q.no] = (bill.qty, q.qty)
    # 与门禁 v4 的独立复算逐条对齐（清单量, 定额单位量）
    assert got["B1-204"] == (Decimal("12.065"), Decimal("0.12065")), got["B1-204"]
    assert got["A6-29"] == (Decimal("2.13"), Decimal("2.13")), got["A6-29"]
    assert got["A6-45"] == (Decimal("2.13"), Decimal("0.213")), got["A6-45"]
    assert got["A6-51"] == (Decimal("1.468"), Decimal("0.1468")), got["A6-51"]
    assert got["A6-18"] == (Decimal("1.468"), Decimal("1.468")), got["A6-18"]
    assert got["A4-476"] == (Decimal("0.09"), Decimal("0.09")), got["A4-476"]


# ---------------------------------------------------------------- 2008 锚（A1-1，系数 100）
def test_2008_single_division_is_rejected():
    """A1-1：清单量 100 m²、系数 100 → 定额量 1.00、金额 238.53；再除得 2.39。"""
    def build(qty: str) -> Project:
        bill = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                        qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"))
        bill.quotas.append(QuotaItem(no="A1-1", name="", unit="",
                                     qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0")))
        return Project(name="A1-1", units=[Unit(name="u", sections=[
            Section(name="s", bills=[bill])])])

    ok = price_project(build("1"), system_id="jx-2008-2004", profession="建筑工程")
    assert ok.fee["A1"] == Decimal("238.53"), ok.fee
    twice = price_project(build("0.01"), system_id="jx-2008-2004", profession="建筑工程")
    assert twice.fee["A1"] != ok.fee["A1"]
    assert twice.fee["A1"] == Decimal("2.39"), twice.fee
