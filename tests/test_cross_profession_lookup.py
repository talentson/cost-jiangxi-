# -*- coding: utf-8 -*-
"""跨专业定额查阅：装饰定额在 zs2005 等已有专业库中查找，不因单一专业漏计。"""
from __future__ import annotations

import sqlite3
from decimal import Decimal
from pathlib import Path

from tools.engine.attach_quotas import attach_from_workbook
from tools.engine.pricing import DB, price_project
from tools.import_.gccp_xlsx import load_workbook_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

DECORATIVE_NOS = ("B2-27", "B5-259", "B1-1")
# 建筑工程.xlsx 中这 5 条装饰定额（2 个编号各挂 2 条清单）此前因只查 tj2005 进入 missing。
DECORATIVE_HITS = (
    ("010306002002", "B2-27"),
    ("010604002001", "B5-259"),
    ("010606008001", "B5-259"),
    ("010701001001", "B1-1"),
    ("010702001001", "B1-1"),
)
SAMPLE = Path(__file__).resolve().parents[1] / "_tmp" / "lo_out" / "建筑工程.xlsx"


def _rows_for(code: str) -> list[tuple]:
    con = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    try:
        return con.execute(
            'SELECT 库, 编号, 名称, "人工费", "材料费", "机械费", "单位系数" FROM quota WHERE 编号=?',
            (code,),
        ).fetchall()
    finally:
        con.close()


def _decorative_fixture() -> Project:
    bills = []
    for code, no in DECORATIVE_HITS:
        bill = BillItem(
            code=code,
            name=no,
            feature="",
            unit="m2",
            qty=Decimal("1"),
            price=Decimal("0"),
            amount=Decimal("0"),
        )
        bill.quotas.append(
            QuotaItem(
                no=no,
                name="",
                unit="",
                qty=Decimal("1"),
                price=Decimal("0"),
                amount=Decimal("0"),
            )
        )
        bills.append(bill)
    return Project(
        name="装饰定额跨专业查阅算例",
        units=[Unit(name="单位工程", sections=[Section(name="装饰", bills=bills)])],
    )


def test_decorative_codes_exist_only_in_zs2005():
    """只读确认：这 3 个编号在 zs2005，不在 tj2005。不编造费率。"""
    for no in DECORATIVE_NOS:
        rows = _rows_for(no)
        libs = {row[0] for row in rows}
        assert "zs2005" in libs, "%s 应在 zs2005 中：%s" % (no, rows)
        assert "tj2005" not in libs, "%s 不应出现在 tj2005：%s" % (no, rows)


def test_decorative_quotas_found_when_pricing_as_jianzhu():
    project = _decorative_fixture()
    result = price_project(project, system_id="jx-2008-2004", profession="建筑工程")
    missing = {item[:2] for item in result.missing}
    for item in DECORATIVE_HITS:
        assert item not in missing, "定额 %s（清单 %s）应在 zs2005 等已有库中查到，不应记入 missing：%s" % (
            item[1],
            item[0],
            result.missing,
        )
    assert result.check() == Decimal("0.00")
    assert result.total() > Decimal("0.00")
    # 人材机应取自定额库基价（只读查库，不编造）。同一编号挂 2 条时按条累加。
    # 期望值必须走与引擎同一条回退顺序（主专业库优先，再按 PROFESSION_LIB 顺序）。
    # 2026-11-19 更正：`QuotaItem.qty` 是**定额单位量**，引擎不再除单位系数
    #   （源件表-09「数量」列本身就是定额单位数；再除会 56/56 条按系数偏小且不报错）。
    #   本用例挂的 qty=1 即「1 个定额单位」，故期望值 = 定额费 × 1，不做换算。
    # 注：2008 体系 fee 里的 A/B/C 是费用文件项次（直接工程费/单价措施费/未计价材料），
    # 不是人材机；人材机看 PriceResult.labor / material / machine。
    from tools.engine.pricing import PROFESSION_LIB, q2
    order = []
    for lib in ("tj2005", *PROFESSION_LIB.values()):
        if lib not in order:
            order.append(lib)
    expected_a = expected_b = expected_c = Decimal("0")
    for _code, no in DECORATIVE_HITS:
        rows_by_lib = {}
        for row in _rows_for(no):
            rows_by_lib.setdefault(row[0], row)     # 同库同编号可能多行，引擎取 LIMIT 1 = 首行
        lib = next((x for x in order if x in rows_by_lib), None)
        assert lib is not None, no
        hit = rows_by_lib[lib]
        expected_a += Decimal(str(hit[3]))
        expected_b += Decimal(str(hit[4]))
        expected_c += Decimal(str(hit[5]))
    assert result.labor == q2(expected_a)
    assert result.material == q2(expected_b)
    assert result.machine == q2(expected_c)


def test_unknown_quota_still_reported_in_missing():
    project = _decorative_fixture()
    project.units[0].sections[0].bills[0].quotas.append(
        QuotaItem(
            no="ZZ-999",
            name="不存在",
            unit="",
            qty=Decimal("1"),
            price=Decimal("0"),
            amount=Decimal("0"),
        )
    )
    result = price_project(project, system_id="jx-2008-2004", profession="建筑工程")
    assert ("010306002002", "ZZ-999") in {item[:2] for item in result.missing}
    for item in DECORATIVE_HITS:
        assert item not in {i[:2] for i in result.missing}


def test_jianzhu_sample_decorative_quotas_found():
    assert SAMPLE.is_file(), "缺少本地已转换样本：%s" % SAMPLE
    project = load_workbook_project(str(SAMPLE))
    attach_from_workbook(project, str(SAMPLE))
    result = price_project(project, system_id="jx-2008-2004", profession="建筑工程")
    missing = {item[:2] for item in result.missing}
    for item in DECORATIVE_HITS:
        assert item not in missing, "样本组价后仍缺 %s：%s" % (item, result.missing)
    leftover_deco = [item for item in result.missing if item[1] in DECORATIVE_NOS]
    assert leftover_deco == [], leftover_deco
    assert result.check() == Decimal("0.00")
    assert result.total() != Decimal("0.00")
