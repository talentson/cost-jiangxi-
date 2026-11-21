# -*- coding: utf-8 -*-
"""表-09 配对挂到表-08 导入结果：定额含量保持 Decimal，不编造单价或数量。"""
from __future__ import annotations

import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import openpyxl

from tools.engine.attach_quotas import attach_from_workbook, attach_pairs
from tools.engine.extract_nas_pairs import pairs_from_book
from tools.engine.pricing import price_project
from tools.import_.gccp_xlsx import load_workbook_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
from tools.pricing_cli import project_from_dict

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "pricing_cli.py"
PYTHON = sys.executable
SAMPLE = ROOT / "_tmp" / "lo_out" / "建筑工程.xlsx"
FENGYUAN = (
    ROOT / "samples" / "白改黑" / "高新区航空小镇基础设施一期工程（结算审核）"
    / "白改黑道路及梧桐大道附属" / "丰源路" / "丰源路.xlsx"
)


def _all_bills(project: Project) -> list[BillItem]:
    return [bill for unit in project.units for section in unit.sections for bill in section.bills]


def _all_quotas(project: Project) -> list[QuotaItem]:
    return [quota for bill in _all_bills(project) for quota in bill.quotas]


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, str(CLI), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _read_table04_k(path: Path, key: str = "M") -> Decimal:
    """读表-04 的总造价行。2008 体系（江西2004费用文件）总造价代号是 M，不是 K。"""
    wb = openpyxl.load_workbook(path, data_only=True)
    try:
        assert "表-04" in wb.sheetnames, "缺少表-04，实际工作表：%s" % (wb.sheetnames,)
        ws = wb["表-04"]
        for row in ws.iter_rows(values_only=True):
            if row and str(row[0]).strip() == key:
                raw = row[2]
                assert raw is not None, "表-04 的 %s 金额为空" % key
                return Decimal(str(raw))
        raise AssertionError("表-04 中没有代号为 %s 的行" % key)
    finally:
        wb.close()


def _workbook_text(path: Path) -> str:
    wb = openpyxl.load_workbook(path, data_only=True)
    try:
        parts: list[str] = []
        for ws in wb.worksheets:
            parts.append(ws.title or "")
            for row in ws.iter_rows(values_only=True):
                for value in row:
                    if value is not None:
                        parts.append(str(value))
        return "\n".join(parts)
    finally:
        wb.close()


def _sheet_titles(path: Path) -> list[str]:
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        return [ws.title for ws in wb.worksheets]
    finally:
        wb.close()


def test_attach_pairs_uses_decimal_hanliang_and_skips_unmatched_bills():
    bill = BillItem(
        code="010101001001", name="平整场地", feature="", unit="m2",
        qty=Decimal("146.36"), price=Decimal("0"), amount=Decimal("0"),
    )
    orphan = BillItem(
        code="010412008001", name="无配对清单", feature="", unit="m2",
        qty=Decimal("10"), price=Decimal("0"), amount=Decimal("0"),
    )
    project = Project(
        name="算例",
        units=[Unit(name="单位工程", sections=[Section(name="土石方", bills=[bill, orphan])])],
    )
    hanliang = Decimal("0.001")
    pairs = [
        ("010101001001", "A1-130", "场地平整30cm内 推土机(75kw)", hanliang),
        ("999999999999", "A1-1", "不存在的清单", Decimal("1")),
    ]
    attached = attach_pairs(project, pairs)
    assert attached == 1
    assert len(bill.quotas) == 1
    assert len(orphan.quotas) == 0
    quota = bill.quotas[0]
    assert quota.no == "A1-130"
    assert quota.name == "场地平整30cm内 推土机(75kw)"
    assert isinstance(quota.qty, Decimal)
    assert quota.qty == bill.qty * hanliang == Decimal("0.14636")
    assert quota.price == Decimal("0")
    assert quota.amount == Decimal("0")


def test_attach_pairs_is_idempotent_on_same_bill_and_quota():
    bill = BillItem(
        code="010101001001", name="平整场地", feature="", unit="m2",
        qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"),
    )
    project = Project(
        name="算例",
        units=[Unit(name="单位工程", sections=[Section(name="土石方", bills=[bill])])],
    )
    pairs = [("010101001001", "A1-130", "场地平整", Decimal("0.001"))]
    assert attach_pairs(project, pairs) == 1
    assert attach_pairs(project, pairs) == 0
    assert len(bill.quotas) == 1
    assert bill.quotas[0].qty == Decimal("0.1")


def test_local_nas_workbook_attach_matches_extracted_pairs():
    assert SAMPLE.is_file(), "缺少本地已转换样本：%s" % SAMPLE
    pairs = pairs_from_book(str(SAMPLE))
    project = load_workbook_project(str(SAMPLE))
    assert all(len(bill.quotas) == 0 for bill in _all_bills(project))

    attached = attach_from_workbook(project, str(SAMPLE))
    bills = _all_bills(project)
    quotas = _all_quotas(project)
    assert attached == len(pairs)
    assert len(quotas) == len(pairs)
    assert sum(1 for bill in bills if bill.quotas) == len({p[0] for p in pairs})

    by_code = {bill.code: bill for bill in bills}
    # 2026-11-19：同一清单里同一定额可以挂多次（刷两遍＝两条），所以按**多重集**比对，
    # 不再要求 (清单, 编号) 唯一。判据：每条配对都能在目标清单里找到对应条数。
    from collections import Counter

    want = Counter((p[0], p[1]) for p in pairs)
    got = Counter((bill.code, q.no) for bill in bills for q in bill.quotas)
    assert got == want, (got - want, want - got)

    for code, no, name, hanliang in pairs:
        assert isinstance(hanliang, Decimal)
        bill = by_code[code]
        matched = [q for q in bill.quotas if q.no == no]
        assert len(matched) == want[(code, no)], \
            "清单 %s 的 %s 应挂 %d 条，实挂 %d" % (code, no, want[(code, no)], len(matched))
        for quota in matched:
            assert quota.name == name
            assert isinstance(quota.qty, Decimal)
            assert quota.qty == bill.qty * hanliang
            assert quota.price == Decimal("0")
            assert quota.amount == Decimal("0")

    orphan = by_code.get("010412008001")
    if orphan is not None:
        assert orphan.quotas == []


def test_import_price_cli_table04_k_matches_engine_and_is_nonzero(tmp_path: Path):
    assert SAMPLE.is_file(), "缺少本地已转换样本：%s" % SAMPLE
    json_out = tmp_path / "jianzhu.json"
    xlsx_out = tmp_path / "jianzhu.xlsx"

    imported = _run(["import", str(SAMPLE), "--out", str(json_out)])
    assert imported.returncode == 0, imported.stderr or imported.stdout
    data = json.loads(json_out.read_text(encoding="utf-8"))
    quota_count = 0
    for unit in data["units"]:
        for section in unit["sections"]:
            for bill in section["bills"]:
                for quota in bill["quotas"]:
                    quota_count += 1
                    assert isinstance(quota["qty"], str)
                    Decimal(quota["qty"])
                    assert Decimal(quota["price"]) == Decimal("0")
                    assert Decimal(quota["amount"]) == Decimal("0")
    pairs = pairs_from_book(str(SAMPLE))
    assert quota_count == len(pairs)

    priced = _run(["price", str(json_out), "--system", "jx-2008-2004",
                   "--profession", "建筑工程", "--out", str(xlsx_out)])
    assert priced.returncode == 0, priced.stderr or priced.stdout

    project, _, _ = project_from_dict(data)
    expected = price_project(project, system_id="jx-2008-2004", profession="建筑工程")
    assert expected.total() != Decimal("0.00")
    assert expected.check() == Decimal("0.00")
    assert _read_table04_k(xlsx_out) == expected.total()
    text = _workbook_text(xlsx_out)
    assert "审定" not in text


def test_fengyuan_has_no_table09_and_default_import_does_not_invent_quotas(tmp_path: Path):
    assert FENGYUAN.is_file(), "找不到样本：%s" % FENGYUAN
    titles = _sheet_titles(FENGYUAN)
    assert not any(
        ("综合单价分析" in (t or "").replace(" ", "")) or (t or "").replace(" ", "").startswith("表-09")
        for t in titles
    ), "丰源路 unexpectedly has 表-09: %s" % titles

    project = load_workbook_project(str(FENGYUAN))
    attached = attach_from_workbook(project, str(FENGYUAN))
    assert attached == 0
    assert _all_quotas(project) == []

    json_out = tmp_path / "fengyuan.json"
    imported = _run(["import", str(FENGYUAN), "--out", str(json_out)])
    assert imported.returncode == 0, imported.stderr or imported.stdout
    data = json.loads(json_out.read_text(encoding="utf-8"))
    quotas = [
        q
        for u in data["units"]
        for s in u["sections"]
        for b in s["bills"]
        for q in b.get("quotas") or []
    ]
    assert quotas == []
