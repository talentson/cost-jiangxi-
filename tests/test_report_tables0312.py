# -*- coding: utf-8 -*-
"""表-03 单项工程汇总 / 表-12 规费税金（2026-12-03 补表，先红后绿）。

口径（brief 与江西标准成果书「表-01 ~ 表-13」）：

1. **sheet 顺序**：``表-01 → 表-02 → 表-03 → 表-04 → 表-05 → 表-06 → 表-07 →
   表-08 → 表-09 → 表-10 → 表-11 → 表-12 → 表-13``。表-03 在表-04 之前，
   表-07 在表-04 与表-08 之间，表-12 在表-11 之后、表-13 之前。
2. **表-03 一行一个单位工程**，金额全部从 ``result`` 取；税金沿用表-08 的
   ``_std_allocate_tax`` 分摊（不是另造一套算法），分摊不掉就写 ``NO_AMOUNT``。
3. **表-12 分两段**：规费段（取不到明细就只写「规费（合计）」并注明明细未提供）、
   税金段（计税基数 / 税率 / 税金 / 合计，扣了专业暂估要把扣除项单列）。
4. **税率必须真取**：测试用一个非 9% 的合成结果证明实现没有写死 9%。

期望数字来自 ``tests/fixtures_heshenglu.py`` 的源表核对值与手算分摊值，不从实现回读。
"""
from __future__ import annotations

import pytest

from tests.fixtures_report import DEMO_RESULT

#: 江西标准成果书的 13 张表（顺序即 sheet 顺序；表-01/02/05/06/10 于 2026-12-03 补入）
SHEETS = ("表-01封面", "表-02总说明",
          "表-03单项工程汇总", "表-04分部分项", "表-05措施项目汇总", "表-06其他项目",
          "表-07人工材料机械汇总", "表-08清单汇总", "表-09综合单价", "表-10主要材料",
          "表-11措施", "表-12规费税金", "表-13税金")

#: 合盛路源表核对值（docs/reference/各年度数据完整性评估.md 第二十二节）
HESHENGLU_PRE = 9416408.15
HESHENGLU_TAX = 847476.73
HESHENGLU_TOTAL = 10263884.88
HESHENGLU_BOQ = 9083195.18
HESHENGLU_MEASURE = 115821.65
HESHENGLU_GUIFEI = 217391.32

#: 手算分摊税金（各专业税前 ÷ 三专业税前之和 × 项目级税金，0.01 四舍五入）
UNIT_TAX = [683454.88, 93360.98, 70660.87]
UNIT_TOTAL = [8292485.87, 1132766.21, 857341.55]
UNIT_PRE = [7609030.99, 1039405.23, 786680.68]


def _rows(ws):
    header = [c.value for c in ws[1]]
    return header, [dict(zip(header, r))
                    for r in ws.iter_rows(min_row=2, values_only=True)]


def _wb(result, tmp_path, name="成果书.xlsx", **kw):
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard
    return load_workbook(export_standard(result, str(tmp_path / name), **kw))


def _total(rows):
    return [r for r in rows if r.get("source") == "合计"][-1]


def _footnotes(rows):
    return [r for r in rows if str(r.get("序号") or "") == "注"]


def _heshenglu_result():
    from tools.engine import fee_engine
    from tests.fixtures_heshenglu import HESHENGLU_PROJECT as P
    return fee_engine.compute_multi(
        P["units"], tax_mode="一般计税", region="在市区", tax_rate_override=9.0,
        measure_override=P["措施费覆盖"], standard="2017")


# ============================================================ sheet 顺序

def test_jiangxi_standard_sheet_order(tmp_path):
    """表-03 在表-04 前，表-12 在表-11 后、表-13 前。"""
    wb = _wb(_heshenglu_result(), tmp_path, "顺序.xlsx")
    assert tuple(wb.sheetnames) == SHEETS
    assert wb.sheetnames.index("表-03单项工程汇总") < wb.sheetnames.index("表-04分部分项")
    assert (wb.sheetnames.index("表-11措施")
            < wb.sheetnames.index("表-12规费税金")
            < wb.sheetnames.index("表-13税金"))


# ============================================================ 表-03

def test_table03_header_and_one_row_per_unit(tmp_path):
    """一行一个单位工程，列头钉死；合计行在、source 写「合计」。"""
    wb = _wb(_heshenglu_result(), tmp_path, "表03.xlsx")
    header, rows = _rows(wb["表-03单项工程汇总"])
    assert header == ["序号", "单位工程", "分部分项", "措施项目", "其他项目",
                      "规费", "未归属差额", "税金", "合计", "source"]

    units = [r for r in rows if r["单位工程"] in ("市政建筑", "建筑", "市政安装")]
    assert [r["单位工程"] for r in units] == ["市政建筑", "建筑", "市政安装"]
    assert [float(r["分部分项"]) for r in units] == pytest.approx(
        [7300000.00, 1000000.00, 783195.18], abs=0.005)
    # 行内自洽：合计 = 分部分项 + 措施 + 其他 + 规费 + 未归属差额 + 税金
    for r in units:
        parts = sum(float(r[k]) for k in
                    ("分部分项", "措施项目", "其他项目", "规费", "未归属差额", "税金"))
        assert float(r["合计"]) == pytest.approx(parts, abs=0.02)
        assert float(r["未归属差额"]) == pytest.approx(0.0, abs=0.02)
    assert _total(rows)["source"] == "合计"


def test_table03_unit_tax_reuses_table08_allocation(tmp_path):
    """税金列必须是表-08 那套分摊结果（同一个函数），不是另算一遍。"""
    wb = _wb(_heshenglu_result(), tmp_path, "表03分摊.xlsx")
    _, rows03 = _rows(wb["表-03单项工程汇总"])
    _, rows08 = _rows(wb["表-08清单汇总"])
    u03 = [r for r in rows03 if r["单位工程"] in ("市政建筑", "建筑", "市政安装")]
    u08 = [r for r in rows08 if r["单位工程"] in ("市政建筑", "建筑", "市政安装")]

    assert [float(r["税金"]) for r in u03] == pytest.approx(UNIT_TAX, abs=0.005)
    assert [float(r["税金"]) for r in u08] == pytest.approx(UNIT_TAX, abs=0.005)
    assert [float(r["合计"]) for r in u03] == pytest.approx(UNIT_TOTAL, abs=0.005)
    assert [float(r["税前工程造价"]) for r in u08] == pytest.approx(UNIT_PRE, abs=0.005)
    # Σ 专业税金 == 项目级税金
    assert round(sum(float(r["税金"]) for r in u03), 2) == pytest.approx(
        HESHENGLU_TAX, abs=0.02)


def test_table03_total_equals_table08_project_total(tmp_path):
    """合计 = 表-08 项目级合计 = 10,263,884.88；跨专业差额在表内显式占一行。"""
    wb = _wb(_heshenglu_result(), tmp_path, "表03合计.xlsx")
    _, rows03 = _rows(wb["表-03单项工程汇总"])
    _, rows08 = _rows(wb["表-08清单汇总"])
    total03, total08 = _total(rows03), _total(rows08)

    assert float(total03["合计"]) == pytest.approx(HESHENGLU_TOTAL)
    assert float(total08["合计"]) == pytest.approx(HESHENGLU_TOTAL)
    assert float(total03["税金"]) == pytest.approx(HESHENGLU_TAX)
    assert float(total03["分部分项"]) == pytest.approx(HESHENGLU_BOQ)
    assert float(total03["措施项目"]) == pytest.approx(HESHENGLU_MEASURE)
    assert float(total03["规费"]) == pytest.approx(HESHENGLU_GUIFEI)

    # 三专业税前之和 9,435,116.90 ≠ 项目税前 9,416,408.15（措施费源表覆盖差额）
    units = [r for r in rows03 if r["单位工程"] in ("市政建筑", "建筑", "市政安装")]
    assert round(sum(float(r["合计"]) for r in units), 2) == pytest.approx(
        10282593.63, abs=0.02)
    gap = [r for r in rows03
           if r["source"] in ("computed", "copied_from_source")
           and ("调整" in str(r["单位工程"]) or "差额" in str(r["单位工程"]))]
    assert len(gap) == 1, "跨专业差额必须在表-03 里占一行，不许摊进专业行"
    assert float(gap[0]["合计"]) == pytest.approx(-18708.75, abs=0.02)
    assert gap[0]["source"] == "copied_from_source"


def test_table03_footnote_states_table08_relation(tmp_path):
    """表脚必须写清与表-08 的关系（同一批数据的另一个视角）。"""
    wb = _wb(_heshenglu_result(), tmp_path, "表03表脚.xlsx")
    _, rows = _rows(wb["表-03单项工程汇总"])
    text = " ".join(str(v) for r in _footnotes(rows) for v in r.values()
                    if v not in (None, ""))
    assert "表-08" in text
    assert "10,263,884.88" in text or "10263884.88" in text
    assert "分摊" in text          # 分摊口径必须跟着表-03 走


def test_table03_single_specialty_degrades_to_one_row(tmp_path):
    """单专业（无分专业列表）退化一行，金额取自顶层。"""
    wb = _wb(DEMO_RESULT, tmp_path, "表03单专业.xlsx")
    header, rows = _rows(wb["表-03单项工程汇总"])
    data = [r for r in rows if r["source"] in ("computed", "copied_from_source")]
    assert len(data) == 1
    r = data[0]
    assert r["单位工程"] == DEMO_RESULT["工程名称"]
    assert float(r["分部分项"]) == pytest.approx(6840.00)
    assert float(r["措施项目"]) == pytest.approx(4200.00)
    assert float(r["其他项目"]) == pytest.approx(1000.00)
    assert float(r["规费"]) == pytest.approx(1500.00)
    assert float(r["税金"]) == pytest.approx(1218.60)
    assert float(r["合计"]) == pytest.approx(14758.60)
    assert float(_total(rows)["合计"]) == pytest.approx(14758.60)


def test_table03_without_tax_writes_no_amount(tmp_path):
    """项目级没税金时写「—」，不许用 0.00 冒充。"""
    from tools.engine.cost_report import NO_AMOUNT
    result = {"分专业": [{"单位工程": "A", "分部分项": 100.00,
                          "税前工程造价": 100.00, "规费": 0.0}]}
    wb = _wb(result, tmp_path, "表03无税.xlsx")
    _, rows = _rows(wb["表-03单项工程汇总"])
    a = [r for r in rows if r["单位工程"] == "A"][0]
    assert a["税金"] == NO_AMOUNT
    assert a["合计"] == NO_AMOUNT


# ============================================================ 表-12

def test_table12_header_and_two_segments(tmp_path):
    """规费段 + 税金段；规费明细取不到时只写一行并注明「明细未提供」。

    2026-12-03：``compute_multi`` 已把规费分项汇总进 ``规费明细``，合盛路整条链路
    会走「逐项展开」分支（见 ``tests/test_guifei_detail_bridge.py``）。本条验的是
    **取不到明细时的退化路径**，所以显式摘掉 ``规费明细``——断言一个字都不放松。
    """
    result = _heshenglu_result()
    result.pop("规费明细", None)
    wb = _wb(result, tmp_path, "表12.xlsx")
    header, rows = _rows(wb["表-12规费税金"])
    assert header == ["序号", "费用项目", "计算基数", "税率%", "金额", "税金",
                      "合计", "说明", "source"]
    by = {str(r["费用项目"]): r for r in rows if r["费用项目"]}

    gf = by["规费（合计）"]
    assert float(gf["金额"]) == pytest.approx(HESHENGLU_GUIFEI)
    assert "明细未提供" in str(gf["说明"])

    assert float(by["税前工程造价"]["金额"]) == pytest.approx(HESHENGLU_PRE)
    assert float(by["计税基数（税前工程造价 − 计税扣除）"]["金额"]) == pytest.approx(
        HESHENGLU_PRE)
    vat = by["增值税（一般计税）"]
    assert float(vat["计算基数"]) == pytest.approx(HESHENGLU_PRE)
    assert float(vat["税率%"]) == pytest.approx(9.0)
    assert float(vat["税金"]) == pytest.approx(HESHENGLU_TAX)
    assert float(vat["合计"]) == pytest.approx(HESHENGLU_TOTAL)

    total = _total(rows)
    assert float(total["税金"]) == pytest.approx(HESHENGLU_TAX)
    assert float(total["合计"]) == pytest.approx(HESHENGLU_TOTAL)


def test_table12_rate_is_read_from_result_not_hardcoded(tmp_path):
    """税率真取：合成结果给 7.5%，表上就得是 7.5%。"""
    result = {"税前工程造价": 100000.00, "计税扣除": 0.0, "计税基数": 100000.00,
              "税率": 7.5, "税金": 7500.00, "费用合计": 107500.00,
              "规费": 0.0}
    wb = _wb(result, tmp_path, "表12税率.xlsx")
    _, rows = _rows(wb["表-12规费税金"])
    vat = [r for r in rows if r["费用项目"] and "增值税" in str(r["费用项目"])][0]
    assert float(vat["税率%"]) == pytest.approx(7.5)
    assert float(vat["税金"]) == pytest.approx(7500.00)


def test_table12_deduct_row_is_listed_separately(tmp_path):
    """计税基数扣了专业工程暂估价时，扣除项必须单列，基数要能对出来。"""
    result = {"税前工程造价": 1000000.00, "计税扣除": 50000.00,
              "计税基数": 950000.00, "税率": 9.0, "税金": 85500.00,
              "费用合计": 1085500.00, "规费": 12000.00}
    wb = _wb(result, tmp_path, "表12扣除.xlsx")
    _, rows = _rows(wb["表-12规费税金"])
    by = {str(r["费用项目"]): r for r in rows if r["费用项目"]}
    assert "计税扣除（专业工程暂估价）" in by
    assert float(by["计税扣除（专业工程暂估价）"]["金额"]) == pytest.approx(-50000.00)
    assert float(by["计税基数（税前工程造价 − 计税扣除）"]["金额"]) == pytest.approx(
        950000.00)
    vat = [r for r in rows if r["费用项目"] and str(r["费用项目"]).startswith("增值税")][0]
    assert float(vat["税金"]) == pytest.approx(85500.00)


def test_table12_reguifei_detail_when_provided(tmp_path):
    """给了规费构成就按构成列；金额之和要等于规费合计。"""
    result = {"税前工程造价": 1000.00, "计税扣除": 0.0, "计税基数": 1000.00,
              "税率": 9.0, "税金": 90.00, "费用合计": 1090.00,
              "规费": 60.00,
              "规费明细": [{"费用项目": "社会保险费", "计算基数": 500.00, "费率%": 8.0,
                            "金额": 40.00},
                           {"费用项目": "住房公积金", "计算基数": 500.00, "费率%": 4.0,
                            "金额": 20.00}]}
    wb = _wb(result, tmp_path, "表12规费明细.xlsx")
    _, rows = _rows(wb["表-12规费税金"])
    by = {str(r["费用项目"]): r for r in rows if r["费用项目"]}
    assert float(by["社会保险费"]["金额"]) == pytest.approx(40.00)
    assert float(by["住房公积金"]["金额"]) == pytest.approx(20.00)
    assert "规费（合计）" not in by
    assert round(sum(float(by[k]["金额"]) for k in ("社会保险费", "住房公积金")),
                 2) == pytest.approx(60.00)


def test_table12_footnote_states_table13_relation(tmp_path):
    """表脚注明与表-13 的关系（同一计税基数/税率/税金）。"""
    wb = _wb(_heshenglu_result(), tmp_path, "表12表脚.xlsx")
    _, rows = _rows(wb["表-12规费税金"])
    text = " ".join(str(v) for r in _footnotes(rows) for v in r.values()
                    if v not in (None, ""))
    assert "表-13" in text
    assert "计税基数" in text or "税率" in text


def test_table12_without_tax_writes_no_amount(tmp_path):
    """没有税金数据时税金/合计写「—」，不写 0.00。"""
    from tools.engine.cost_report import NO_AMOUNT
    result = {"规费": 500.00, "税前工程造价": 1000.00}
    wb = _wb(result, tmp_path, "表12无税.xlsx")
    _, rows = _rows(wb["表-12规费税金"])
    total = _total(rows)
    assert total["税金"] == NO_AMOUNT
    assert total["合计"] == NO_AMOUNT
