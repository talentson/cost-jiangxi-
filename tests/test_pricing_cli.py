# -*- coding: utf-8 -*-
"""Task 6 并行 CLI：import / price 子进程出口（不改 tools/cli.py）。"""
from __future__ import annotations

import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import openpyxl

from tools.engine.pricing import price_project
from tools.import_.gccp_xlsx import load_workbook_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "pricing_cli.py"
PYTHON = sys.executable
SAMPLE = (
    ROOT / "samples" / "白改黑" / "高新区航空小镇基础设施一期工程（结算审核）"
    / "白改黑道路及梧桐大道附属" / "丰源路" / "丰源路.xlsx"
)


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, str(CLI), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _read_table04_total(path: Path, key: str = "M") -> Decimal:
    wb = openpyxl.load_workbook(path, data_only=True)
    try:
        assert "表-04" in wb.sheetnames, f"缺少表-04，实际工作表：{wb.sheetnames}"
        ws = wb["表-04"]
        for row in ws.iter_rows(values_only=True):
            if row and str(row[0]).strip() == key:
                raw = row[2]
                assert raw is not None, f"表-04 的 {key} 金额为空"
                return Decimal(str(raw))
        raise AssertionError(f"表-04 中没有代号为 {key} 的行")
    finally:
        wb.close()


_read_table04_k = _read_table04_total          # 旧名保留：读的仍是总造价行（2008 体系为 M）


def _read_table04_raw(path: Path, key: str) -> str:
    """读表-04 某费用行的**原文**（可能是「缺源·不出数」，不是数字）。

    用途：无源体系（2013/2024）的费项不得写成 0.00 冒充「算出来是 0」。
    见 tests/test_fee_row_source.py（同一判据的专项用例）。
    """
    wb = openpyxl.load_workbook(path, data_only=True)
    try:
        ws = wb["表-04"]
        for row in ws.iter_rows(values_only=True):
            if row and str(row[0]).strip() == key:
                return "" if row[2] is None else str(row[2])
        raise AssertionError(f"表-04 中没有代号为 {key} 的行")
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


def _one_quota_project() -> Project:
    bill = BillItem(
        code="010101001001", name="平整场地", feature="", unit="m2",
        qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"),
    )
    bill.quotas.append(QuotaItem(
        no="A1-1", name="人工平整场地", unit="100m2",
        qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"),
    ))
    return Project(
        name="算例",
        units=[Unit(name="单位工程", sections=[Section(name="土石方工程", bills=[bill])])],
    )


def _project_payload(project: Project, **extra) -> dict:
    def q(item: QuotaItem) -> dict:
        return {
            "no": item.no, "name": item.name, "unit": item.unit,
            "qty": str(item.qty), "price": str(item.price), "amount": str(item.amount),
        }

    def b(item: BillItem) -> dict:
        return {
            "code": item.code, "name": item.name, "feature": item.feature,
            "unit": item.unit, "qty": str(item.qty), "price": str(item.price),
            "amount": str(item.amount), "quotas": [q(x) for x in item.quotas],
        }

    payload = {
        "name": project.name,
        "units": [
            {
                "name": unit.name,
                "sections": [
                    {"name": section.name, "bills": [b(item) for item in section.bills]}
                    for section in unit.sections
                ],
            }
            for unit in project.units
        ],
    }
    payload.update(extra)
    return payload


def test_import_and_price_roundtrip_fengyuan(tmp_path: Path):
    assert SAMPLE.exists(), f"找不到样本：{SAMPLE}"
    json_out = tmp_path / "fengyuan.json"
    xlsx_out = tmp_path / "fengyuan.xlsx"

    imported = _run(["import", str(SAMPLE), "--out", str(json_out)])
    assert imported.returncode == 0, imported.stderr or imported.stdout
    assert json_out.exists() and json_out.stat().st_size > 0

    data = json.loads(json_out.read_text(encoding="utf-8"))
    source = load_workbook_project(str(SAMPLE))
    assert data.get("name") == source.name
    bills = [b for u in source.units for s in u.sections for b in s.bills]
    assert len(bills) > 20

    priced = _run(
        ["price", str(json_out), "--system", "jx-2008-2004",
         "--profession", "建筑工程", "--out", str(xlsx_out)]
    )
    # 丰源路无表-09，没有定额可组价，不能把 K=0.00 当成成功。
    assert priced.returncode != 0, priced.stdout + "\n" + priced.stderr
    report = (priced.stdout or "") + "\n" + (priced.stderr or "")
    expected = price_project(source, system_id="jx-2008-2004", profession="建筑工程")
    assert f"总造价={expected.total()}" in report
    assert f"check={expected.check()}" in report
    assert xlsx_out.exists() and xlsx_out.stat().st_size > 0
    assert _read_table04_k(xlsx_out) == expected.total()


def test_price_table04_k_matches_engine_for_known_quota(tmp_path: Path):
    project = _one_quota_project()
    json_out = tmp_path / "sample.json"
    xlsx_out = tmp_path / "sample.xlsx"
    json_out.write_text(
        json.dumps(_project_payload(project), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    priced = _run(
        ["price", str(json_out), "--system", "jx-2008-2004",
         "--profession", "建筑工程", "--out", str(xlsx_out)]
    )
    assert priced.returncode == 0, priced.stderr or priced.stdout
    assert xlsx_out.exists()

    expected = price_project(project, system_id="jx-2008-2004", profession="建筑工程")
    assert expected.total() > 0
    assert _read_table04_k(xlsx_out) == expected.total()
    report = (priced.stdout or "") + "\n" + (priced.stderr or "")
    assert f"总造价={expected.total()}" in report
    assert f"check={expected.check()}" in report


def test_price_2024_stays_pending_not_approved(tmp_path: Path):
    project = _one_quota_project()
    json_out = tmp_path / "sample_2024.json"
    xlsx_out = tmp_path / "sample_2024.xlsx"
    json_out.write_text(
        json.dumps(
            _project_payload(project, caliber="2024", status="待核实"),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    priced = _run(
        ["price", str(json_out), "--system", "jx-2024-pending",
         "--profession", "建筑工程", "--out", str(xlsx_out)]
    )
    # Chief 2026-11-18 裁决：整个体系取不到一条定额价 → 退 1（判事实，不判状态名）。
    # 2024 一条都取不到价，原来这里期望 0 是按旧行为写的，已按裁决改。
    assert priced.returncode == 1, priced.stderr or priced.stdout
    text = _workbook_text(xlsx_out)
    assert "待核实" in text
    assert "审定" not in text
    assert "规费" not in text, "2024 口径的 fee 不得出现「规费」"
    expected = price_project(project, system_id="jx-2024-pending", profession="建筑工程")
    # Chief 2026-11-18：无源费项不得写 0.00 冒充「算出来是 0」——表内必须写「缺源·不出数」。
    assert expected.fee_missing == set(expected.fee), (
        "2024 取到价 0 条时每个费项都必须进 fee_missing；实测 %r" % (expected.fee_missing,))
    assert _read_table04_raw(xlsx_out, expected.total_key) == "缺源·不出数"


def test_price_exits_nonzero_when_json_has_no_quotas(tmp_path: Path):
    bill = BillItem(
        code="010101001001", name="平整场地", feature="", unit="m2",
        qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"),
    )
    project = Project(
        name="无定额算例",
        units=[Unit(name="单位工程", sections=[Section(name="土石方工程", bills=[bill])])],
    )
    json_out = tmp_path / "no_quotas.json"
    xlsx_out = tmp_path / "no_quotas.xlsx"
    json_out.write_text(
        json.dumps(_project_payload(project), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    priced = _run(
        ["price", str(json_out), "--system", "jx-2008-2004",
         "--profession", "建筑工程", "--out", str(xlsx_out)]
    )
    assert priced.returncode != 0, priced.stdout + "\n" + priced.stderr
    report = (priced.stdout or "") + "\n" + (priced.stderr or "")
    expected = price_project(project, system_id="jx-2008-2004", profession="建筑工程")
    assert expected.total() == Decimal("0.00")
    assert f"总造价={expected.total()}" in report
    assert f"check={expected.check()}" in report


def test_price_surfaces_missing_quotas(tmp_path: Path):
    bill = BillItem(
        code="010101001001", name="平整场地", feature="", unit="m2",
        qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"),
    )
    bill.quotas.append(QuotaItem(
        no="ZZ-NOT-A-QUOTA", name="不存在的定额", unit="100m2",
        qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0"),
    ))
    bill.quotas.append(QuotaItem(
        no="A1-1", name="人工平整场地", unit="100m2",
        qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"),
    ))
    project = Project(
        name="缺项算例",
        units=[Unit(name="单位工程", sections=[Section(name="土石方工程", bills=[bill])])],
    )
    json_out = tmp_path / "missing.json"
    xlsx_out = tmp_path / "missing.xlsx"
    json_out.write_text(
        json.dumps(_project_payload(project), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    priced = _run(
        ["price", str(json_out), "--system", "jx-2008-2004",
         "--profession", "建筑工程", "--out", str(xlsx_out)]
    )
    assert priced.returncode == 0, priced.stderr or priced.stdout
    report = (priced.stdout or "") + "\n" + (priced.stderr or "")
    assert "ZZ-NOT-A-QUOTA" in report
    assert "010101001001" in report
    assert xlsx_out.exists()
    wb = openpyxl.load_workbook(xlsx_out, data_only=True)
    try:
        assert "缺项" in wb.sheetnames, f"缺少缺项表，实际工作表：{wb.sheetnames}"
        ws = wb["缺项"]
        cells = []
        for row in ws.iter_rows(values_only=True):
            cells.extend(str(v) for v in row if v is not None)
        blob = "\n".join(cells)
        assert "ZZ-NOT-A-QUOTA" in blob
        assert "010101001001" in blob
    finally:
        wb.close()
    expected = price_project(project, system_id="jx-2008-2004", profession="建筑工程")
    assert _read_table04_k(xlsx_out) == expected.total()
    assert f"总造价={expected.total()}" in report
    assert f"check={expected.check()}" in report


def test_exit_code_nonzero_when_identity_fails():
    from tools.pricing_cli import exit_code_for_price

    result = price_project(_one_quota_project(), system_id="jx-2008-2004",
                           profession="建筑工程")
    assert result.check() == 0
    result.fee[result.total_key] = result.total() + Decimal("1.00")
    assert result.check() != 0
    assert exit_code_for_price(result, quota_count=1) != 0


def test_exit_code_zero_when_quotas_and_identity_ok():
    from tools.pricing_cli import exit_code_for_price

    result = price_project(_one_quota_project(), system_id="jx-2008-2004",
                           profession="建筑工程")
    assert result.check() == 0
    assert exit_code_for_price(result, quota_count=1) == 0
