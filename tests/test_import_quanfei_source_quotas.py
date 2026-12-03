# -*- coding: utf-8 -*-
"""全费表-04 源表子目导入：按清单编码挂到 source_quotas，不写入套法。

阶段 4.1 只读入表-04 源表子目，不改取费公式，不把子目写入 BillItem.quotas，
不送入 fee_engine。清单合价与子目合价之和的分位差如实记录，不凑平。
抽查数字独立从样例工作簿读出，不以导入对象自述为据。
"""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from tools.import_.gccp_xlsx import (
    CODE_RE,
    _find_source_quota_sheet,
    load_workbook_project,
    read_source_quota_rows,
)
from tools.import_.gbq_source import attach_quotas_from_source, load_source_project
from tools.model.project import BillItem, PriceComposition, SourceQuotaItem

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

# 清单数 / 子目数 / 表-08 合计（阶段 1 已锁定）
COUNTS = {
    "建筑": (35, 54, Decimal("505767.64")),
    "装饰": (10, 23, Decimal("103511.96")),
    "安装": (32, 33, Decimal("21228.93")),
}

# 清单合价 vs 子目合价之和（子目之和 − 清单合价），不凑平
EXPECTED_GAPS = {
    "建筑": (28, Decimal("7.67"), Decimal("9.97"), Decimal("1.85"), "011207001003"),
    "装饰": (7, Decimal("-1.23"), Decimal("1.83"), Decimal("0.82"), "011201001011"),
    "安装": (7, Decimal("-0.97"), Decimal("2.63"), Decimal("1.77"), "030411004016"),
}

# 独立从源表-04 读出的抽查值（人工/材料/机械/管理/利润/总价措施/规费/增值税）
SPOT_010101001005 = {
    "no": "1-134",
    "name": "机械平整场地",
    "unit": "100m2",
    "qty": Decimal("4.8891"),
    "price": Decimal("166.23"),
    "amount": Decimal("812.72"),
    "comp": (
        Decimal("7.74"),
        Decimal("0"),
        Decimal("121.22"),
        Decimal("1.81"),
        Decimal("1.16"),
        Decimal("1.27"),
        Decimal("19.3"),
        Decimal("13.73"),
    ),
}
SPOT_011101003005_NOS = ["11-9 换", "11-4 换", "5-122", "补子目1", "5-1"]
SPOT_031301017003 = {
    "no": "BM17",
    "name_part": "脚手架搭拆费",
    "unit": "元",
    "qty": Decimal("1"),
    "price": Decimal("224.71"),
    "amount": Decimal("224.71"),
}

# 建筑中同一编号多次出现的子目（跨清单，源表保序全保留）
DUP_4_66_HUAN = 2

HESHENG_TOTAL = Decimal("9083195.18")

INDEP_QUOTA_NO_RE = re.compile(
    r"^(?:\d+(?:-\d+)+(?:\s*换)?|补子目\d+|BM\d+)$"
)


def _bills(project):
    return [b for u in project.units for s in u.sections for b in s.bills]


def _as_tuple(comp: PriceComposition) -> tuple[Decimal, ...]:
    return (
        comp.labor,
        comp.material,
        comp.machine,
        comp.overhead,
        comp.profit,
        comp.measure,
        comp.statutory,
        comp.vat,
    )


def _cell(row, idx):
    if idx is None or idx >= len(row) or row[idx] is None:
        return ""
    return str(row[idx]).strip()


def _dec(value) -> Decimal:
    if value is None:
        return Decimal("0")
    text = str(value).strip().replace(",", "").replace("，", "").replace("－", "-")
    if text in ("", "—", "-", "/", "无"):
        return Decimal("0")
    return Decimal(text)


def _independent_table04(path: Path) -> list[dict]:
    """只读源表-04，不走导入模块，供对账。"""
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = None
    for sheet in wb.worksheets:
        title = sheet.title.replace(" ", "")
        if title.startswith("表-04") and ("含子目" in title or "构成明细" in title) and "汇总" not in title:
            ws = sheet
            break
    assert ws is not None, f"源表缺少合格表-04：{path}"
    rows = [tuple(r) for r in ws.iter_rows(values_only=True)]
    wb.close()

    bills: list[dict] = []
    current = None
    colmap: dict[str, int] | None = None
    keys = ("项目编码", "项目名称", "单位", "工程量", "综合单价", "综合合价")
    comp_keys = ("人工费", "材料费", "机械费", "管理费", "利润", "总价措施", "规费", "增值税")
    for i, row in enumerate(rows):
        texts = [
            "" if v is None else str(v).replace("\n", "").replace(" ", "").strip()
            for v in row
        ]
        if "项目编码" in texts and "项目名称" in texts:
            colmap = {}
            for r in rows[i : i + 2]:
                for idx, value in enumerate(r):
                    if value is None:
                        continue
                    name = str(value).replace("\n", "").replace(" ", "").strip()
                    name = name.replace("（元）", "").replace("(元)", "")
                    if name in keys or name in comp_keys:
                        colmap.setdefault(name, idx)
            continue
        if not colmap:
            continue
        code = _cell(row, colmap.get("项目编码"))
        name = _cell(row, colmap.get("项目名称"))
        if CODE_RE.match(code):
            current = {"code": code, "name": name, "amount": _dec(_cell(row, colmap.get("综合合价"))), "quotas": []}
            bills.append(current)
            continue
        if INDEP_QUOTA_NO_RE.match(code) and current is not None:
            current["quotas"].append(
                {
                    "no": code,
                    "name": name,
                    "unit": _cell(row, colmap.get("单位")),
                    "qty": _dec(_cell(row, colmap.get("工程量"))),
                    "price": _dec(_cell(row, colmap.get("综合单价"))),
                    "amount": _dec(_cell(row, colmap.get("综合合价"))),
                    "comp": tuple(_dec(_cell(row, colmap.get(k))) for k in comp_keys),
                }
            )
    return bills


def test_source_quota_item_and_billitem_default_remain_compatible():
    item = SourceQuotaItem(
        no="1-134",
        name="机械平整场地",
        unit="100m2",
        qty=Decimal("4.8891"),
        price=Decimal("166.23"),
        amount=Decimal("812.72"),
    )
    assert item.composition is None
    bill = BillItem(
        code="010101001005",
        name="平整场地",
        feature="1.机械平整场地。",
        unit="m2",
        qty=Decimal("488.91"),
        price=Decimal("1.66"),
        amount=Decimal("811.59"),
    )
    assert bill.quotas == []
    assert bill.source_quotas == []
    assert bill.composition is None


def test_read_source_quota_rows_keeps_bill_across_header_and_keeps_duplicates():
    rows = [
        ("分部分项工程和单价措施项目清单与计价表",),
        ("工程名称:测试单位",),
        (
            "序号",
            "项目编码",
            "项目名称",
            "项目特征描述",
            "单位",
            None,
            "工程量",
            "全费综合单价构成（元）",
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            "综合单价（元）",
            "综合合价（元）",
        ),
        (None, None, None, None, None, None, None, "人工费", "材料费", "机械费", "管理费", "利润", None, "总价措施", "规费", "增值税"),
        (None, "1", "土石方工程"),
        (
            1,
            "010101001005",
            "平整场地",
            "1.机械平整场地。",
            "m2",
            None,
            Decimal("488.91"),
            Decimal("0.08"),
            None,
            Decimal("1.21"),
            Decimal("0.02"),
            Decimal("0.01"),
            None,
            Decimal("0.01"),
            Decimal("0.19"),
            Decimal("0.14"),
            Decimal("1.66"),
            Decimal("811.59"),
        ),
        ("分部分项工程和单价措施项目清单与计价表",),
        ("工程名称:测试单位", None, None, None, None, None, None, None, None, None, None, None, "第  2  页"),
        (
            "序号",
            "项目编码",
            "项目名称",
            "项目特征描述",
            "单位",
            None,
            "工程量",
            "全费综合单价构成（元）",
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            "综合单价（元）",
            "综合合价（元）",
        ),
        (None, None, None, None, None, None, None, "人工费", "材料费", "机械费", "管理费", "利润", None, "总价措施", "规费", "增值税"),
        (
            None,
            "1-134",
            "机械平整场地",
            None,
            "100m2",
            None,
            Decimal("4.8891"),
            Decimal("7.74"),
            None,
            Decimal("121.22"),
            Decimal("1.81"),
            Decimal("1.16"),
            None,
            Decimal("1.27"),
            Decimal("19.3"),
            Decimal("13.73"),
            Decimal("166.23"),
            Decimal("812.72"),
        ),
        (None, "3.1", "砌筑工程"),
        (
            2,
            "011101003005",
            "混凝土固化剂楼地面",
            "",
            "m2",
            None,
            Decimal("161.5"),
            Decimal("31.43"),
            Decimal("147.29"),
            Decimal("1.6"),
            Decimal("4.49"),
            Decimal("2.96"),
            None,
            Decimal("4.49"),
            Decimal("3.96"),
            Decimal("17.66"),
            Decimal("213.89"),
            Decimal("34543.24"),
        ),
        (None, "补子目1", "素水泥浆", None, "100m2", None, Decimal("1.615"), Decimal("102"), Decimal("83.31"), None, Decimal("10.45"), Decimal("7.11"), None, Decimal("13.61"), Decimal("10.77"), Decimal("20.45"), Decimal("247.7"), Decimal("400.04")),
        (None, "补子目1", "素水泥浆又一次", None, "100m2", None, Decimal("1.615"), Decimal("102"), Decimal("83.31"), None, Decimal("10.45"), Decimal("7.11"), None, Decimal("13.61"), Decimal("10.77"), Decimal("20.45"), Decimal("247.7"), Decimal("400.04")),
        (
            3,
            "031301017003",
            "脚手架搭拆",
            "",
            "项",
            None,
            Decimal("1"),
            Decimal("60.14"),
            Decimal("111.69"),
            None,
            Decimal("9"),
            Decimal("6.69"),
            None,
            Decimal("9.22"),
            Decimal("9.42"),
            Decimal("18.55"),
            Decimal("224.71"),
            Decimal("224.71"),
        ),
        (None, "BM17", "脚手架搭拆费(第四册 电气设备安装工程)", None, "元", None, Decimal("1"), Decimal("60.14"), Decimal("111.69"), None, Decimal("9"), Decimal("6.69"), None, Decimal("9.22"), Decimal("9.42"), Decimal("18.55"), Decimal("224.71"), Decimal("224.71")),
        (None, None, "土石方工程合计", None, None, None, None, None, None, None, None, None, None, None, None, None, None, Decimal("811.59")),
    ]
    by_code = read_source_quota_rows(rows)
    assert list(by_code) == ["010101001005", "011101003005", "031301017003"]
    first = by_code["010101001005"]
    assert len(first) == 1
    assert first[0].no == "1-134"
    assert first[0].name == "机械平整场地"
    assert first[0].unit == "100m2"
    assert first[0].qty == Decimal("4.8891")
    assert first[0].price == Decimal("166.23")
    assert first[0].amount == Decimal("812.72")
    assert _as_tuple(first[0].composition) == SPOT_010101001005["comp"]
    cement = by_code["011101003005"]
    assert [q.no for q in cement] == ["补子目1", "补子目1"]
    assert cement[0].name == "素水泥浆"
    assert cement[1].name == "素水泥浆又一次"
    scaffold = by_code["031301017003"]
    assert len(scaffold) == 1
    assert scaffold[0].no == "BM17"
    assert "脚手架搭拆费" in scaffold[0].name
    assert scaffold[0].unit == "元"
    assert scaffold[0].qty == Decimal("1")
    assert scaffold[0].price == scaffold[0].amount == Decimal("224.71")


def test_find_source_quota_sheet_accepts_detail_and_skips_summary():
    path = PATHS["建筑"]
    assert path.is_file(), f"缺少样例：{path}"
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        ws = _find_source_quota_sheet(wb)
        assert ws is not None
        title = ws.title.replace(" ", "")
        assert title.startswith("表-04")
        assert "含子目" in title or "构成明细" in title
        assert "汇总" not in title
    finally:
        wb.close()

    assert HESHENG.is_file(), f"缺少样例：{HESHENG}"
    wb = openpyxl.load_workbook(HESHENG, data_only=True, read_only=True)
    try:
        assert _find_source_quota_sheet(wb) is None
    finally:
        wb.close()


@pytest.mark.parametrize("label", ["建筑", "装饰", "安装"])
def test_meirongting_source_quotas_align_with_table04(label):
    path = PATHS[label]
    assert path.is_file(), f"缺少样例：{path}"
    bill_count, quota_count, total = COUNTS[label]
    independent = _independent_table04(path)
    assert len(independent) == bill_count
    assert sum(len(b["quotas"]) for b in independent) == quota_count
    assert all(b["quotas"] for b in independent)

    project = load_workbook_project(str(path))
    bills = _bills(project)
    assert len(bills) == bill_count
    assert project.total() == total
    assert all(b.composition is not None for b in bills)
    assert all(b.quotas == [] for b in bills)

    imported = {b.code: b.source_quotas for b in bills}
    assert set(imported) == {b["code"] for b in independent}
    assert all(imported[b.code] for b in bills)
    assert sum(len(qs) for qs in imported.values()) == quota_count

    for src in independent:
        got = imported[src["code"]]
        assert [q.no for q in got] == [q["no"] for q in src["quotas"]], f"{label} {src['code']} 子目编号顺序"
        assert [q.qty for q in got] == [q["qty"] for q in src["quotas"]]
        assert [q.price for q in got] == [q["price"] for q in src["quotas"]]
        assert [q.amount for q in got] == [q["amount"] for q in src["quotas"]]
        assert [q.unit for q in got] == [q["unit"] for q in src["quotas"]]
        for item, expected in zip(got, src["quotas"], strict=True):
            assert item.name == expected["name"]
            assert item.composition is not None
            assert _as_tuple(item.composition) == expected["comp"]

    gap_rows, signed, abs_sum, max_abs, max_code = EXPECTED_GAPS[label]
    gaps = []
    for bill in bills:
        subtotal = sum((q.amount for q in bill.source_quotas), Decimal("0"))
        delta = subtotal - bill.amount
        if delta != 0:
            gaps.append((bill.code, delta))
    assert len(gaps) == gap_rows
    assert sum((g[1] for g in gaps), Decimal("0")) == signed
    assert sum((g[1].copy_abs() for g in gaps), Decimal("0")) == abs_sum
    biggest = max(gaps, key=lambda g: g[1].copy_abs())
    assert biggest[0] == max_code
    assert biggest[1].copy_abs() == max_abs


def test_spot_check_jianzhu_site_leveling():
    path = PATHS["建筑"]
    independent = _independent_table04(path)
    src = next(b for b in independent if b["code"] == "010101001005")
    assert len(src["quotas"]) == 1
    q = src["quotas"][0]
    assert q["no"] == SPOT_010101001005["no"]
    assert q["name"] == SPOT_010101001005["name"]
    assert q["unit"] == SPOT_010101001005["unit"]
    assert q["qty"] == SPOT_010101001005["qty"]
    assert q["price"] == SPOT_010101001005["price"]
    assert q["amount"] == SPOT_010101001005["amount"]
    assert q["comp"] == SPOT_010101001005["comp"]

    project = load_workbook_project(str(path))
    bill = next(b for b in _bills(project) if b.code == "010101001005")
    assert bill.quotas == []
    assert len(bill.source_quotas) == 1
    got = bill.source_quotas[0]
    assert got.no == "1-134"
    assert got.name == "机械平整场地"
    assert got.unit == "100m2"
    assert got.qty == Decimal("4.8891")
    assert got.price == Decimal("166.23")
    assert got.amount == Decimal("812.72")
    assert _as_tuple(got.composition) == SPOT_010101001005["comp"]


def test_spot_check_zhuangshi_keeps_quota_after_page_header():
    path = PATHS["装饰"]
    independent = _independent_table04(path)
    src = next(b for b in independent if b["code"] == "011101003005")
    assert [q["no"] for q in src["quotas"]] == SPOT_011101003005_NOS
    assert src["quotas"][3]["name"] == "素水泥浆"

    project = load_workbook_project(str(path))
    bill = next(b for b in _bills(project) if b.code == "011101003005")
    assert bill.quotas == []
    assert [q.no for q in bill.source_quotas] == SPOT_011101003005_NOS
    assert bill.source_quotas[2].no == "5-122"
    assert bill.source_quotas[3].no == "补子目1"
    assert bill.source_quotas[3].name == "素水泥浆"


def test_spot_check_anzhuang_scaffold_measure():
    path = PATHS["安装"]
    independent = _independent_table04(path)
    src = next(b for b in independent if b["code"] == "031301017003")
    assert len(src["quotas"]) == 1
    q = src["quotas"][0]
    assert q["no"] == "BM17"
    assert SPOT_031301017003["name_part"] in q["name"]
    assert q["unit"] == "元"
    assert q["qty"] == Decimal("1")
    assert q["price"] == q["amount"] == Decimal("224.71")

    project = load_workbook_project(str(path))
    bill = next(b for b in _bills(project) if b.code == "031301017003")
    assert bill.quotas == []
    assert len(bill.source_quotas) == 1
    got = bill.source_quotas[0]
    assert got.no == "BM17"
    assert "脚手架搭拆费" in got.name
    assert got.unit == "元"
    assert got.qty == Decimal("1")
    assert got.price == got.amount == Decimal("224.71")


def test_jianzhu_keeps_duplicate_quota_numbers():
    path = PATHS["建筑"]
    independent = _independent_table04(path)
    src_count = sum(1 for b in independent for q in b["quotas"] if q["no"] == "4-66 换")
    assert src_count == DUP_4_66_HUAN

    project = load_workbook_project(str(path))
    got_count = sum(1 for b in _bills(project) for q in b.source_quotas if q.no == "4-66 换")
    assert got_count == src_count == DUP_4_66_HUAN
    # 两条分属不同清单，数量不同，不得被去成一条
    owners = [
        (b.code, q.qty, q.amount)
        for b in _bills(project)
        for q in b.source_quotas
        if q.no == "4-66 换"
    ]
    assert owners == [
        ("010401008009", Decimal("2.701"), Decimal("13396.99")),
        ("010401008010", Decimal("0.338"), Decimal("1845.26")),
    ]


def test_hesheng_summary_table04_leaves_source_quotas_empty():
    assert HESHENG.is_file(), f"缺少样例：{HESHENG}"
    project = load_workbook_project(str(HESHENG))
    bills = _bills(project)
    assert bills
    assert all(b.source_quotas == [] for b in bills)
    assert all(b.quotas == [] for b in bills)
    diff = abs(project.total() - HESHENG_TOTAL)
    assert diff <= Decimal("0.05"), f"合盛路合计与约定不符：{project.total()} vs {HESHENG_TOTAL}"


def test_building_19_keeps_table09_quotas_and_empty_source_quotas():
    assert SAMPLE_19.is_file(), f"缺少样例：{SAMPLE_19}"
    project = load_source_project(str(SAMPLE_19))
    attached = attach_quotas_from_source(project, str(SAMPLE_19))
    bills = _bills(project)
    assert len(bills) == 5
    assert attached > 0
    assert all(b.source_quotas == [] for b in bills)
    with_quotas = [b for b in bills if b.quotas]
    assert len(with_quotas) == 4
    nos = [q.no for b in bills for q in b.quotas]
    assert "B1-204" in nos
    assert len(nos) == 6
