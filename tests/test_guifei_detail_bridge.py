# -*- coding: utf-8 -*-
"""规费明细从取费引擎贯通到成果书表-12（2026-12-03，先红后绿）。

背景（实测确认）：``fee_engine.compute_2017()`` 的 ``分项`` 里已经带着每一条规费
（社会保险费 / 住房公积金 / 工程排污费，含基数名称、基数、费率、金额），但
``compute_multi()`` 汇总时只留下 ``规费`` 合计就把它丢了，于是表-12 只能写
「规费（合计）… 明细未提供」。

口径（brief 给定，不许自创）：

1. ``compute_multi()`` 返回新键 ``规费明细``：把各专业 ``分项`` 中
   ``类别 == "规费"`` 的项**按项目名合并**（同名相加），结构
   ``[{"项目": …, "金额": …, "来源专业": [...]}, …]``。
2. ``规费明细`` 各项之和 == ``result["规费"]``（容差 0.02）；**原有 ``规费``
   合计值一个字都不许变**（合盛路 217,391.32 是与源表对过账的）。
3. 各专业都没有规费分项（2024 口径、无费率）时 ``规费明细`` 给 ``[]``，
   **不伪造**。
4. 表-12：有 ``规费明细`` 就逐项展开（不再写「规费（合计）」一行），
   没有就保持现状（合计 + 「明细未提供」）。

期望数字全部来自 ``tests/fixtures_heshenglu.py`` 与按费率手算，不从实现回读。
"""
from __future__ import annotations

import pytest

#: 合盛路三专业规费（按 2017 费率手算：基数＝定额人工费＋定额机械费）
#: 市政建筑 1,240,583.27 × (12.32% / 3.12% / 0.16%)
#: 建筑       131,176.08 × (13.11% / 3.32% / 0.17%)
#: 市政安装    18,370.93 × ( 8.97% / 2.27% / 0.11%)
GUIFEI_ITEMS = {
    "社会保险费": 171684.91,
    "住房公积金": 43478.27,
    "工程排污费": 2228.14,
}
GUIFEI_TOTAL = 217391.32

#: 规费明细各行的来源单位工程（合盛路三个单位工程）
SOURCE_UNITS = {"市政建筑", "建筑", "市政安装"}


def _heshenglu():
    from tools.engine import fee_engine
    from tests.fixtures_heshenglu import HESHENGLU_PROJECT as P
    return fee_engine.compute_multi(
        P["units"], tax_mode="一般计税", region="在市区", tax_rate_override=9.0,
        measure_override=P["措施费覆盖"], standard="2017")


# ============================================================ 1 引擎层


def test_compute_multi_returns_guifei_detail_merged_by_item():
    """compute_multi 返回规费明细，同名跨专业合并，金额为各专业之和。"""
    r = _heshenglu()
    detail = r.get("规费明细")
    assert isinstance(detail, list) and detail, "compute_multi 未返回规费明细"

    by = {d["项目"]: d for d in detail}
    assert list(by) == list(GUIFEI_ITEMS), "规费项目名或顺序不对：%r" % list(by)
    for name, amount in GUIFEI_ITEMS.items():
        assert by[name]["金额"] == pytest.approx(amount, abs=0.02), name
        assert set(by[name]["来源专业"]) == SOURCE_UNITS, name


def test_compute_multi_guifei_detail_sums_to_guifei_total():
    """Σ规费明细 == 规费合计；且合计值本身一分不动。"""
    r = _heshenglu()
    assert r["规费"] == pytest.approx(GUIFEI_TOTAL, abs=0.02)
    assert round(sum(float(d["金额"]) for d in r["规费明细"]), 2) == pytest.approx(
        r["规费"], abs=0.02)


def test_compute_multi_guifei_detail_empty_for_2024():
    """2024 口径无独立规费：给空列表，不伪造条目。"""
    from tools.engine import fee_engine
    r = fee_engine.compute_multi(
        [{"单位工程": "甲", "专业": "建筑工程", "人工费": 100000.0,
          "分部分项": 800000.0}], standard="2024")
    assert r["规费明细"] == []
    assert r["规费"] == 0.0


def test_compute_multi_guifei_detail_empty_when_no_rate():
    """取不到费率的专业（无费率）不贡献明细，也不编造。"""
    from tools.engine import fee_engine
    r = fee_engine.compute_multi(
        [{"单位工程": "甲", "专业": "不存在的专业", "人工费": 100000.0,
          "分部分项": 800000.0}])
    assert r["规费明细"] == []
    assert r["规费"] == 0.0


# ============================================================ 2 表-12 端到端


def _sheet_rows(ws):
    header = [c.value for c in ws[1]]
    return header, [dict(zip(header, r))
                    for r in ws.iter_rows(min_row=2, values_only=True)]


def _total(rows):
    return [r for r in rows if r.get("source") == "合计"][-1]


def test_table12_expands_guifei_detail_rows(tmp_path):
    """表-12 规费段逐项展开，相加 == 217,391.32，且不再写「规费（合计）」。"""
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard

    wb = load_workbook(export_standard(_heshenglu(), str(tmp_path / "表12.xlsx")))
    _, rows = _sheet_rows(wb["表-12规费税金"])
    by = {str(r["费用项目"]): r for r in rows if r["费用项目"]}

    assert "规费（合计）" not in by, "有明细却仍写合计行"
    for name, amount in GUIFEI_ITEMS.items():
        assert name in by, "表-12 缺规费明细行：%s" % name
        assert float(by[name]["金额"]) == pytest.approx(amount, abs=0.02), name

    detail_sum = round(sum(float(by[n]["金额"]) for n in GUIFEI_ITEMS), 2)
    assert detail_sum == pytest.approx(GUIFEI_TOTAL, abs=0.02)


def test_table12_guifei_detail_matches_table03_and_table08(tmp_path):
    """表-12 规费明细之和 == 表-03 与表-08 的规费列合计（同一笔钱）。"""
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard

    wb = load_workbook(export_standard(_heshenglu(), str(tmp_path / "对账.xlsx")))
    _, rows12 = _sheet_rows(wb["表-12规费税金"])
    by = {str(r["费用项目"]): r for r in rows12 if r["费用项目"]}
    detail_sum = round(sum(float(by[n]["金额"]) for n in GUIFEI_ITEMS), 2)
    assert detail_sum == pytest.approx(GUIFEI_TOTAL, abs=0.02)

    # 表-03：三个单位工程行逐行相加 == 明细之和；项目级合计行同值
    _, rows03 = _sheet_rows(wb["表-03单项工程汇总"])
    unit_sum = round(sum(float(r["规费"]) for r in rows03
                         if isinstance(r.get("序号"), int)), 2)
    assert unit_sum == pytest.approx(detail_sum, abs=0.02), "表-03 单位工程行"
    assert float(_total(rows03)["规费"]) == pytest.approx(detail_sum, abs=0.02), "表-03 合计"

    # 表-08：项目级合计行同值（该表另有「分专业明细合计」小计行，不参与相加）
    _, rows08 = _sheet_rows(wb["表-08清单汇总"])
    assert float(_total(rows08)["规费"]) == pytest.approx(detail_sum, abs=0.02), "表-08 合计"
