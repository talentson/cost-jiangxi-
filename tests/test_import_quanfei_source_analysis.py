# -*- coding: utf-8 -*-
"""全费表-05 源表分析导入：按清单挂到 source_analysis，不写入套法或 source_quotas。

阶段 4.4.1 只导入并对账表-05，不改取费公式，不把 91/102 升为官方单价，
不改编制台存取和页面。表-05 数量是含量；构成保持「管理费和利润」「税金」
合并口径，不拆成八项 PriceComposition。
抽查数字独立从样例工作簿读出，不以导入对象自述为据。
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

import openpyxl
import pytest

from tools.import_.gccp_xlsx import (
    CODE_RE,
    _find_source_analysis_sheet,
    load_workbook_project,
    read_source_analysis_rows,
)
from tools.import_.gbq_source import attach_quotas_from_source, load_source_project
from tools.model.project import (
    BillItem,
    PriceComposition,
    SourceAnalysis,
    SourceAnalysisComposition,
    SourceAnalysisMaterial,
    SourceAnalysisQuota,
    SourceQuotaItem,
)

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "samples" / "GBQ样本" / "景德镇市二手车交易市场项目(0)" / "汽车美容厅"
HESHENG = (
    ROOT
    / "samples"
    / "白改黑"
    / "高新区航空小镇基础设施一期工程（结算审核）"
    / "白改黑道路及梧桐大道附属"
    / "合盛路"
    / "合盛路.xlsx"
)
SAMPLE_19 = ROOT / "samples" / "导出" / "gbq_all" / "19#楼室外钢梯" / "19#楼室外钢梯.xls"

PATHS = {
    "建筑": BASE / "汽车美容厅-建筑" / "汽车美容厅-建筑.xlsx",
    "装饰": BASE / "汽车美容厅-装饰" / "汽车美容厅-装饰.xlsx",
    "安装": BASE / "汽车美容厅-安装" / "汽车美容厅-安装.xlsx",
}

# 清单数 / 表-04 子目数 / 表-05 分析子目数 / 表-08 合计
COUNTS = {
    "建筑": (35, 54, 54, Decimal("505767.64")),
    "装饰": (10, 23, 23, Decimal("103511.96")),
    "安装": (32, 33, 33, Decimal("21228.93")),
}

# 卡片级工日分类：含 102 的卡片计为 102，其余含 91 的计为 91（与计划 91×29+102×5 一致）
DAY_COUNTS = {
    "建筑": (29, 5, 34, 35),
    "装饰": (1, 9, 10, 10),
    "安装": (31, 0, 31, 32),
}

SPOT_QTY_QUOTA = Decimal("4.8891")
SPOT_QTY_CONTENT = Decimal("0.01")
SPOT_1_134_RATES = (
    Decimal("7.74"),
    Decimal("0"),
    Decimal("121.22"),
    Decimal("2.97"),
    Decimal("1.27"),
    Decimal("19.3"),
    Decimal("13.73"),
)
SPOT_1_134_AMOUNTS = (
    Decimal("0.08"),
    Decimal("0"),
    Decimal("1.21"),
    Decimal("0.03"),
    Decimal("0.01"),
    Decimal("0.19"),
    Decimal("0.14"),
)
SPOT_SOURCE_QUOTA_COMP = (
    Decimal("7.74"),
    Decimal("0"),
    Decimal("121.22"),
    Decimal("1.81"),
    Decimal("1.16"),
    Decimal("1.27"),
    Decimal("19.3"),
    Decimal("13.73"),
)

HESHENG_TOTAL = Decimal("9083195.18")

INDEP_QUOTA_NO_RE = re.compile(
    r"^(?:\d+(?:-\d+)+(?:\s*换)?|补子目\d+|BM\d+)$"
)


def _bills(project):
    return [b for u in project.units for s in u.sections for b in s.bills]


def _cell(row, idx):
    if idx is None or idx >= len(row) or row[idx] is None:
        return ""
    return str(row[idx]).replace("\n", "").strip()


def _dec(value) -> Decimal:
    if value is None:
        return Decimal("0")
    text = str(value).strip().replace(",", "").replace("，", "").replace("－", "-")
    if text in ("", "—", "-", "/", "无"):
        return Decimal("0")
    try:
        return Decimal(text)
    except InvalidOperation:
        return Decimal("0")


def _comp_tuple(comp: SourceAnalysisComposition) -> tuple[Decimal, ...]:
    return (
        comp.labor,
        comp.material,
        comp.machine,
        comp.overhead_and_profit,
        comp.measure,
        comp.statutory,
        comp.tax,
    )


def _classify_day(labels: list[str]) -> str | None:
    text = "".join(labels)
    if "102" in text:
        return "102"
    if "91" in text:
        return "91"
    return None


def _split_day_labels(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(";") if part.strip()]


def _independent_table05(path: Path) -> list[dict]:
    """只读源表-05 卡片，不走导入模块，供对账。"""
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = None
    for sheet in wb.worksheets:
        title = sheet.title.replace(" ", "")
        if title.startswith("表-05") and "综合单价分析" in title:
            ws = sheet
            break
    assert ws is not None, f"源表缺少合格表-05：{path}"
    rows = [tuple(r) for r in ws.iter_rows(values_only=True)]
    wb.close()

    cards: list[dict] = []
    current = None
    in_materials = False
    for row in rows:
        c0 = _cell(row, 0)
        c1 = _cell(row, 1)
        joined = "".join(_cell(row, i) for i in range(len(row)))
        if c0 == "项目编码" and CODE_RE.match(_cell(row, 2)):
            current = {
                "code": _cell(row, 2),
                "name": _cell(row, 6),
                "unit": _cell(row, 14),
                "qty": _dec(row[16] if len(row) > 16 else None),
                "unit_price": None,
                "day_labels": [],
                "quotas": [],
                "materials": [],
            }
            cards.append(current)
            in_materials = False
            continue
        if current is None:
            continue
        if "主要材料名称" in joined:
            in_materials = True
            continue
        if in_materials:
            name = c1
            if not name or name.startswith("主要材料名称"):
                continue
            if c0 == "项目编码":
                continue
            current["materials"].append(
                {
                    "name": name,
                    "input_tax_rate": _cell(row, 6),
                    "unit": _cell(row, 8),
                    "qty": _dec(row[9] if len(row) > 9 else None),
                    "price": _dec(row[12] if len(row) > 12 else None),
                    "amount": _dec(row[14] if len(row) > 14 else None),
                    "provisional_price": _dec(row[16] if len(row) > 16 else None),
                    "provisional_amount": _dec(row[18] if len(row) > 18 else None),
                }
            )
            continue
        if INDEP_QUOTA_NO_RE.match(c0):
            current["quotas"].append(
                {
                    "no": c0,
                    "name": c1,
                    "unit": _cell(row, 2),
                    "qty": _dec(row[3] if len(row) > 3 else None),
                    "rates": (
                        _dec(row[4] if len(row) > 4 else None),
                        _dec(row[5] if len(row) > 5 else None),
                        _dec(row[6] if len(row) > 6 else None),
                        _dec(row[8] if len(row) > 8 else None),
                        _dec(row[9] if len(row) > 9 else None),
                        _dec(row[10] if len(row) > 10 else None),
                        _dec(row[11] if len(row) > 11 else None),
                    ),
                    "amounts": (
                        _dec(row[12] if len(row) > 12 else None),
                        _dec(row[14] if len(row) > 14 else None),
                        _dec(row[15] if len(row) > 15 else None),
                        _dec(row[16] if len(row) > 16 else None),
                        _dec(row[17] if len(row) > 17 else None),
                        _dec(row[18] if len(row) > 18 else None),
                        _dec(row[19] if len(row) > 19 else None),
                    ),
                }
            )
            continue
        if "综合工日" in c0 and "综合人工工日" not in c0:
            current["day_labels"].extend(_split_day_labels(c0))
            continue
        if c0.startswith("清单项目综合单价"):
            current["unit_price"] = _dec(row[12] if len(row) > 12 else None)
    return cards


def test_source_analysis_default_keeps_old_billitem_valid():
    bill = BillItem(
        code="010101001005",
        name="平整场地",
        feature="1.机械平整场地。",
        unit="m2",
        qty=Decimal("488.91"),
        price=Decimal("1.66"),
        amount=Decimal("811.59"),
    )
    assert bill.source_analysis is None
    assert bill.source_quotas == []
    analysis = SourceAnalysis()
    assert analysis.day_rate_labels == []
    assert analysis.quotas == []
    assert analysis.materials == []
    quota = SourceAnalysisQuota(
        no="1-134",
        name="机械平整场地",
        unit="100m2",
        qty=Decimal("0.01"),
    )
    assert quota.unit_rates is None
    assert quota.amounts is None
    assert not isinstance(quota, SourceQuotaItem)
    comp = SourceAnalysisComposition(overhead_and_profit=Decimal("2.97"), tax=Decimal("13.73"))
    assert not isinstance(comp, PriceComposition)
    assert not hasattr(comp, "profit")
    assert not hasattr(comp, "vat")
    assert hasattr(comp, "overhead_and_profit")
    assert hasattr(comp, "tax")
    material = SourceAnalysisMaterial(
        name="其他材料费",
        input_tax_rate="",
        unit="",
        qty=Decimal("0"),
        price=Decimal("0"),
        amount=Decimal("356.23"),
        provisional_price=Decimal("0"),
        provisional_amount=Decimal("0"),
    )
    assert material.name == "其他材料费"


def test_find_source_analysis_sheet_accepts_analysis_and_skips_others(tmp_path):
    for label, path in PATHS.items():
        assert path.is_file(), f"缺少样例：{path}"
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        try:
            ws = _find_source_analysis_sheet(wb)
            assert ws is not None, f"{label} 应命中表-05 分析表"
            title = ws.title.replace(" ", "")
            assert title.startswith("表-05")
            assert "综合单价分析" in title
        finally:
            wb.close()

    assert HESHENG.is_file(), f"缺少样例：{HESHENG}"
    wb = openpyxl.load_workbook(HESHENG, data_only=True, read_only=True)
    try:
        assert _find_source_analysis_sheet(wb) is None
    finally:
        wb.close()

    fake = tmp_path / "fake-table05.xlsx"
    out = openpyxl.Workbook()
    out.active.title = "表-05 单位工程招标控制价汇总表"
    out.create_sheet("表-08 分部分项工程量清单与计价表")
    out.save(fake)
    out.close()
    wb = openpyxl.load_workbook(fake, data_only=True, read_only=True)
    try:
        assert _find_source_analysis_sheet(wb) is None
    finally:
        wb.close()


@pytest.mark.parametrize("label", ["建筑", "装饰", "安装"])
def test_meirongting_source_analysis_aligns_with_table05(label):
    path = PATHS[label]
    assert path.is_file(), f"缺少样例：{path}"
    independent = _independent_table05(path)
    bill_n, quota_n, analysis_n, total = COUNTS[label]
    assert len(independent) == bill_n
    assert sum(len(card["quotas"]) for card in independent) == analysis_n

    project = load_workbook_project(str(path))
    bills = _bills(project)
    assert len(bills) == bill_n
    assert sum(len(b.source_quotas) for b in bills) == quota_n
    assert sum(len(b.source_analysis.quotas) for b in bills if b.source_analysis) == analysis_n
    assert all(b.source_analysis is not None for b in bills)
    diff = abs(project.total() - total)
    assert diff <= Decimal("0.05"), f"{label} 合计与约定不符：{project.total()} vs {total}"

    imported = {b.code: b for b in bills}
    for card in independent:
        bill = imported[card["code"]]
        assert bill.source_analysis is not None
        analysis = bill.source_analysis
        assert analysis.day_rate_labels == card["day_labels"]
        assert [q.no for q in analysis.quotas] == [q["no"] for q in card["quotas"]]
        assert len(analysis.quotas) == len(card["quotas"])
        for got, exp in zip(analysis.quotas, card["quotas"]):
            assert got.no == exp["no"]
            assert got.unit == exp["unit"]
            assert got.qty == exp["qty"]
            assert got.unit_rates is not None
            assert got.amounts is not None
            assert isinstance(got.unit_rates, SourceAnalysisComposition)
            assert not isinstance(got.unit_rates, PriceComposition)
            assert _comp_tuple(got.unit_rates) == exp["rates"]
            assert _comp_tuple(got.amounts) == exp["amounts"]
        assert len(analysis.materials) == len(card["materials"])
        for got, exp in zip(analysis.materials, card["materials"]):
            assert got.name == exp["name"]
            assert got.input_tax_rate == exp["input_tax_rate"]
            assert got.unit == exp["unit"]
            assert got.qty == exp["qty"]
            assert got.amount == exp["amount"]

    n91, n102, with_day, card_n = DAY_COUNTS[label]
    classified = [_classify_day(card["day_labels"]) for card in independent]
    assert classified.count("91") == n91
    assert classified.count("102") == n102
    assert sum(1 for c in classified if c is not None) == with_day
    assert len(classified) == card_n
    imported_cls = [_classify_day(b.source_analysis.day_rate_labels) for b in bills]
    assert imported_cls.count("91") == n91
    assert imported_cls.count("102") == n102


def test_spot_check_jianzhu_site_leveling_keeps_two_qty_meanings():
    path = PATHS["建筑"]
    independent = _independent_table05(path)
    card = next(c for c in independent if c["code"] == "010101001005")
    assert card["quotas"][0]["no"] == "1-134"
    assert card["quotas"][0]["qty"] == SPOT_QTY_CONTENT
    assert card["quotas"][0]["name"] == "机械平整场地"
    assert card["quotas"][0]["unit"] == "100m2"
    assert card["quotas"][0]["rates"] == SPOT_1_134_RATES
    assert card["quotas"][0]["amounts"] == SPOT_1_134_AMOUNTS
    assert card["day_labels"] == ["综合工日91元/工日"]

    project = load_workbook_project(str(path))
    bill = next(b for b in _bills(project) if b.code == "010101001005")
    assert len(bill.source_quotas) == 1
    assert bill.source_quotas[0].no == "1-134"
    assert bill.source_quotas[0].qty == SPOT_QTY_QUOTA
    assert isinstance(bill.source_quotas[0].composition, PriceComposition)
    assert (
        bill.source_quotas[0].composition.overhead,
        bill.source_quotas[0].composition.profit,
        bill.source_quotas[0].composition.vat,
    ) == (SPOT_SOURCE_QUOTA_COMP[3], SPOT_SOURCE_QUOTA_COMP[4], SPOT_SOURCE_QUOTA_COMP[7])

    assert bill.source_analysis is not None
    assert len(bill.source_analysis.quotas) == 1
    quota = bill.source_analysis.quotas[0]
    assert quota.no == "1-134"
    assert quota.qty == SPOT_QTY_CONTENT
    assert quota.qty != bill.source_quotas[0].qty
    assert _comp_tuple(quota.unit_rates) == SPOT_1_134_RATES
    assert quota.unit_rates.overhead_and_profit == Decimal("2.97")
    assert quota.unit_rates.tax == Decimal("13.73")
    assert not hasattr(quota.unit_rates, "profit")
    assert not hasattr(quota.unit_rates, "vat")
    assert bill.source_analysis.day_rate_labels == ["综合工日91元/工日"]
    assert bill.source_analysis.unit_price == Decimal("1.66")


def test_spot_check_zhuangshi_keeps_both_day_rate_labels():
    path = PATHS["装饰"]
    independent = _independent_table05(path)
    card = next(c for c in independent if c["code"] == "011101003005")
    assert card["day_labels"] == ["装饰综合工日102元/工日", "综合工日91元/工日"]
    assert [q["no"] for q in card["quotas"]] == ["11-9 换", "11-4 换", "5-122", "补子目1", "5-1"]
    bu = next(q for q in card["quotas"] if q["no"] == "补子目1")
    assert bu["qty"] == Decimal("0.01")
    assert bu["name"] == "素水泥浆"

    project = load_workbook_project(str(path))
    bill = next(b for b in _bills(project) if b.code == "011101003005")
    assert bill.source_analysis is not None
    assert bill.source_analysis.day_rate_labels == [
        "装饰综合工日102元/工日",
        "综合工日91元/工日",
    ]
    assert "102" in "".join(bill.source_analysis.day_rate_labels)
    assert "91" in "".join(bill.source_analysis.day_rate_labels)
    nos = [q.no for q in bill.source_analysis.quotas]
    assert nos == ["11-9 换", "11-4 换", "5-122", "补子目1", "5-1"]
    assert [q.no for q in bill.source_quotas] == nos
    assert all(q.qty == Decimal("0.01") or q.no in {"5-122", "5-1"} for q in bill.source_analysis.quotas)
    analysis_bu = next(q for q in bill.source_analysis.quotas if q.no == "补子目1")
    source_bu = next(q for q in bill.source_quotas if q.no == "补子目1")
    assert analysis_bu.qty == Decimal("0.01")
    assert analysis_bu.qty != source_bu.qty


def test_anzhuang_scaffold_card_has_no_day_rate_and_keeps_bm17():
    path = PATHS["安装"]
    independent = _independent_table05(path)
    card = next(c for c in independent if c["code"] == "031301017003")
    assert card["day_labels"] == []
    assert card["quotas"][0]["no"] == "BM17"
    assert card["quotas"][0]["qty"] == Decimal("1")
    assert "脚手架搭拆费" in card["quotas"][0]["name"]

    project = load_workbook_project(str(path))
    bill = next(b for b in _bills(project) if b.code == "031301017003")
    assert bill.source_analysis is not None
    assert bill.source_analysis.day_rate_labels == []
    assert len(bill.source_analysis.quotas) == 1
    assert bill.source_analysis.quotas[0].no == "BM17"
    assert bill.source_analysis.quotas[0].qty == Decimal("1")
    assert bill.source_quotas[0].no == "BM17"
    assert bill.source_quotas[0].qty == Decimal("1")


def test_jianzhu_vertical_transport_has_no_day_rate_row():
    path = PATHS["建筑"]
    independent = _independent_table05(path)
    none_day = [c["code"] for c in independent if not c["day_labels"]]
    assert none_day == ["011703001005"]
    project = load_workbook_project(str(path))
    bill = next(b for b in _bills(project) if b.code == "011703001005")
    assert bill.source_analysis is not None
    assert bill.source_analysis.day_rate_labels == []
    assert bill.source_analysis.quotas[0].no == "17-90 换"
    assert bill.source_analysis.quotas[0].qty == Decimal("0.01")


def test_page_header_does_not_clear_current_bill_materials():
    path = PATHS["建筑"]
    independent = _independent_table05(path)
    card = next(c for c in independent if c["code"] == "010603001005")
    names = [m["name"] for m in card["materials"]]
    assert any(n.startswith("钢柱") for n in names), f"跨页材料丢失：{names}"
    steel = next(m for m in card["materials"] if m["name"].startswith("钢柱"))
    assert steel["input_tax_rate"] in {"12.75", "12.75%"} or _dec(steel["input_tax_rate"]) == Decimal("12.75")
    assert steel["unit"] == "t"
    assert any(m["name"] == "其他材料费" for m in card["materials"])
    assert any(m["name"] == "材料费小计" for m in card["materials"])

    project = load_workbook_project(str(path))
    bill = next(b for b in _bills(project) if b.code == "010603001005")
    assert bill.source_analysis is not None
    got_names = [m.name for m in bill.source_analysis.materials]
    assert any(n.startswith("钢柱") for n in got_names), f"导入后跨页材料丢失：{got_names}"
    steel = next(m for m in bill.source_analysis.materials if m.name.startswith("钢柱"))
    assert _dec(steel.input_tax_rate) == Decimal("12.75")
    assert steel.unit == "t"
    assert bill.source_analysis.day_rate_labels == [
        "装饰综合工日102元/工日",
        "综合工日91元/工日",
    ]
    assert [q.no for q in bill.source_analysis.quotas] == [
        "6-13",
        "6-41",
        "6-66",
        "6-43 换",
        "14-174",
        "14-180",
    ]
    # 定额工程量仍在 source_quotas，含量不得写回去
    assert bill.source_quotas[0].no == "6-13"
    assert bill.source_quotas[0].qty != bill.source_analysis.quotas[0].qty or bill.source_quotas[0].qty == Decimal("1")


def test_brick_foundation_material_rows_keep_source_dash_as_zero_amount():
    path = PATHS["建筑"]
    independent = _independent_table05(path)
    card = next(c for c in independent if c["code"] == "010401001005")
    other = next(m for m in card["materials"] if m["name"] == "其他材料费")
    subtotal = next(m for m in card["materials"] if m["name"] == "材料费小计")
    assert other["amount"] == Decimal("356.23")
    assert subtotal["amount"] == Decimal("356.23")
    project = load_workbook_project(str(path))
    bill = next(b for b in _bills(project) if b.code == "010401001005")
    names = [m.name for m in bill.source_analysis.materials]
    assert names[:2] == ["其他材料费", "材料费小计"]
    assert bill.source_analysis.materials[0].amount == Decimal("356.23")
    assert bill.source_analysis.materials[0].price == Decimal("0")


def test_hesheng_and_building19_leave_source_analysis_empty():
    assert HESHENG.is_file(), f"缺少样例：{HESHENG}"
    project = load_workbook_project(str(HESHENG))
    bills = _bills(project)
    assert bills
    assert all(b.source_analysis is None for b in bills)
    assert all(b.source_quotas == [] for b in bills)
    assert all(b.quotas == [] for b in bills)
    diff = abs(project.total() - HESHENG_TOTAL)
    assert diff <= Decimal("0.05"), f"合盛路合计与约定不符：{project.total()} vs {HESHENG_TOTAL}"

    assert SAMPLE_19.is_file(), f"缺少样例：{SAMPLE_19}"
    project19 = load_source_project(str(SAMPLE_19))
    attached = attach_quotas_from_source(project19, str(SAMPLE_19))
    bills19 = _bills(project19)
    assert len(bills19) == 5
    assert attached > 0
    assert all(b.source_analysis is None for b in bills19)
    assert all(b.source_quotas == [] for b in bills19)
    with_quotas = [b for b in bills19 if b.quotas]
    assert len(with_quotas) == 4
    nos = [q.no for b in bills19 for q in b.quotas]
    assert "B1-204" in nos
    assert len(nos) == 6


def test_analysis_not_merged_into_source_quotas_or_fee_fields():
    path = PATHS["建筑"]
    project = load_workbook_project(str(path))
    bill = next(b for b in _bills(project) if b.code == "010101001005")
    assert bill.source_quotas[0].qty == SPOT_QTY_QUOTA
    assert bill.source_analysis.quotas[0].qty == SPOT_QTY_CONTENT
    # 不得把含量写进已有 source_quotas / quotas
    assert all(q.qty != SPOT_QTY_CONTENT or q.no != "1-134" for q in bill.source_quotas)
    assert bill.source_analysis.day_rate_labels == ["综合工日91元/工日"]
