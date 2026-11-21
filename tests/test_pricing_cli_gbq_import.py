# -*- coding: utf-8 -*-
"""pricing_cli import: silently open .GBQ4 / .xls / .xlsx and attach table-09 if present."""
from __future__ import annotations

import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from tools.engine.pricing import price_project
from tools.pricing_cli import detect_caliber, project_from_dict

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "pricing_cli.py"
PYTHON = sys.executable

GBQ4_ENCRYPTED = ROOT / "samples" / "GBQ样本" / "19#楼室外钢梯.GBQ4"
XLS_TABLE08_ONLY = (
    ROOT / "out" / "gbq4_export" / "19#楼室外钢梯"
    / "19#楼室外钢梯" / "19#楼室外钢梯.xls"
)
XLS_TABLE09_SUBSTITUTE = ROOT / "samples" / "nas_工程样本" / "建筑工程.xls"
XLSX_JIANZHU = ROOT / "_tmp" / "lo_out" / "建筑工程.xlsx"


def _run(args):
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
        assert "表-04" in wb.sheetnames, "missing 表-04: %s" % (wb.sheetnames,)
        ws = wb["表-04"]
        for row in ws.iter_rows(values_only=True):
            if row and str(row[0]).strip() == key:
                raw = row[2]
                assert raw is not None
                return Decimal(str(raw))
        raise AssertionError("no %s row" % key)
    finally:
        wb.close()


def _all_bills(data: dict) -> list:
    return [
        bill
        for unit in data.get("units") or []
        for section in unit.get("sections") or []
        for bill in section.get("bills") or []
    ]


def _all_quotas(data: dict) -> list:
    return [q for bill in _all_bills(data) for q in bill.get("quotas") or []]


def _write_table08_xlsx(path: Path, bills, extra_sheets=None) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "表-08 分部分项工程和单价措施项目清单与计价表"
    ws["A1"] = "工程名称：测试工程"
    ws["A3"] = "项目编码"
    ws["B3"] = "项目名称"
    ws["C3"] = "项目特征描述"
    ws["D3"] = "计量单位"
    ws["E3"] = "工程量"
    ws["F3"] = "综合单价"
    ws["G3"] = "综合合价"
    for i, (code, name, unit, qty) in enumerate(bills, start=4):
        ws.cell(i, 1, code)
        ws.cell(i, 2, name)
        ws.cell(i, 4, unit)
        ws.cell(i, 5, qty)
        ws.cell(i, 6, 0)
        ws.cell(i, 7, 0)
    for title, rows in extra_sheets or []:
        sheet = wb.create_sheet(title)
        for r_i, row in enumerate(rows, 1):
            for c_i, value in enumerate(row, 1):
                sheet.cell(r_i, c_i, value)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    wb.close()


def _table09_rows(bill_code: str, quotas) -> list:
    rows = [
        ["项目编码", bill_code, "项目名称", "平整场地"],
        ["编码", "名称", "单位", "数量"],
    ]
    for no, name, hanliang in quotas:
        rows.append([no, name, "100m2", hanliang])
    return rows


def _find_teaching_002_xls():
    """在 out\\gbq4_export 下找「第二教学实践楼002.xls」。

    该文件名**有两份同名件**（2026-11-18 实测）：
      · …\\第二教学实践楼001\\…\\第二教学实践楼002.xls   50,973 B  **含补充码 04B001**
      · …\\第二教学实践楼002\\…\\第二教学实践楼002.xls   51,306 B  不含
    优先取含 04B001 的那份（补充码是清单编码解析的边界样本），同名多份时再按路径排序取首个。
    所以**当前取到的是「001 目录下那一份」**——目录或样本变动时它会跟着换，
    别把这个默认结果当成固定路径（勿写死路径）。
    """
    hits = sorted((ROOT / "out" / "gbq4_export").rglob("*第二教学实践楼002.xls"))
    if not hits:
        return None
    preferred, others = [], []
    for path in hits:
        raw = path.read_bytes()
        if b"04B001" in raw or "04B001".encode("utf-16-le") in raw:
            preferred.append(path)
        else:
            others.append(path)
    return (preferred or others)[0]


def test_import_encrypted_gbq4_exits_one_without_inventing(tmp_path: Path):
    assert GBQ4_ENCRYPTED.is_file(), "missing encrypted GBQ4: %s" % GBQ4_ENCRYPTED
    json_out = tmp_path / "should_not_exist.json"
    imported = _run(["import", str(GBQ4_ENCRYPTED), "--out", str(json_out)])
    assert imported.returncode == 1, imported.stdout + "\n" + imported.stderr
    err = imported.stderr or ""
    assert "加密" in err or "GBQ.GSP" in err or "可读" in err, err
    assert "编造" in err or "不能" in err or "解密" in err or "没有" in err, err
    assert not json_out.exists()


def test_import_xls_with_only_table08_has_bills_and_zero_quotas(tmp_path: Path):
    assert XLS_TABLE08_ONLY.is_file(), "missing table-08-only xls: %s" % XLS_TABLE08_ONLY
    json_out = tmp_path / "gangti.json"
    imported = _run(["import", str(XLS_TABLE08_ONLY), "--out", str(json_out)])
    assert imported.returncode == 0, imported.stderr or imported.stdout
    assert json_out.is_file()
    data = json.loads(json_out.read_text(encoding="utf-8"))
    bills = _all_bills(data)
    quotas = _all_quotas(data)
    assert len(bills) >= 1
    assert "011503001001" in {b["code"] for b in bills}
    assert quotas == [], "no valid table-09, must not treat table-08 as table-09: %s" % quotas


def test_import_fails_when_workbook_has_no_table08(tmp_path: Path):
    src = tmp_path / "only_table09.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "表-09 工程量清单综合单价分析表"
    for r_i, row in enumerate(_table09_rows("010101001001", [("A1-1", "人工平整场地", "0.01")]), 1):
        for c_i, value in enumerate(row, 1):
            ws.cell(r_i, c_i, value)
    wb.save(src)
    wb.close()
    json_out = tmp_path / "invented.json"
    imported = _run(["import", str(src), "--out", str(json_out)])
    assert imported.returncode == 1, imported.stdout + "\n" + imported.stderr
    err = (imported.stderr or "") + "\n" + (imported.stdout or "")
    assert "表-08" in err, err
    assert not json_out.exists()


def test_import_synthetic_xlsx_attaches_qty_and_skips_riskless_copy(tmp_path: Path):
    src = tmp_path / "with_t09.xlsx"
    primary = _table09_rows("010101001001", [("A1-1", "人工平整场地", "0.01")])
    riskless = _table09_rows(
        "010101001001",
        [("A1-1", "人工平整场地", "0.99"), ("A9-99", "只出现在不含风险副本", "1")],
    )
    _write_table08_xlsx(
        src,
        bills=[("010101001001", "平整场地", "m2", "100")],
        extra_sheets=[
            ("表-09 工程量清单综合单价分析表", primary),
            ("表-09 工程量清单综合单价分析表（不含风险）", riskless),
        ],
    )
    json_out = tmp_path / "attached.json"
    imported = _run(["import", str(src), "--out", str(json_out)])
    assert imported.returncode == 0, imported.stderr or imported.stdout
    data = json.loads(json_out.read_text(encoding="utf-8"))
    bills = _all_bills(data)
    quotas = _all_quotas(data)
    assert len(bills) == 1 and bills[0]["code"] == "010101001001"
    nos = [q["no"] for q in quotas]
    assert nos == ["A1-1"], "must skip 不含风险 copy: %s" % nos
    assert Decimal(quotas[0]["qty"]) == Decimal("100") * Decimal("0.01")
    assert Decimal(quotas[0]["price"]) == Decimal("0")
    assert Decimal(quotas[0]["amount"]) == Decimal("0")
    assert quotas[0]["name"] == "人工平整场地"


def test_import_does_not_invent_or_rewrite_nonstandard_quota_no(tmp_path: Path):
    src = tmp_path / "buzimu.xlsx"
    rows = _table09_rows("04B001", [("补子目1", "补充子目原文", "1")])
    _write_table08_xlsx(
        src,
        bills=[("04B001", "补充清单", "m2", "10")],
        extra_sheets=[("表-09 工程量清单综合单价分析表", rows)],
    )
    json_out = tmp_path / "buzimu.json"
    imported = _run(["import", str(src), "--out", str(json_out)])
    assert imported.returncode == 0, imported.stderr or imported.stdout
    data = json.loads(json_out.read_text(encoding="utf-8"))
    bills = _all_bills(data)
    quotas = _all_quotas(data)
    assert any(b["code"] == "04B001" for b in bills)
    nos = [q["no"] for q in quotas]
    assert all(no == "补子目1" for no in nos), "must not rewrite/invent quota no: %s" % nos


def test_detect_caliber_reads_xls_without_raising():
    assert XLS_TABLE08_ONLY.is_file(), "missing xls: %s" % XLS_TABLE08_ONLY
    caliber = detect_caliber(str(XLS_TABLE08_ONLY))
    assert caliber is None or isinstance(caliber, str)


def test_import_teaching_building_002_keeps_04B001(tmp_path: Path):
    src = _find_teaching_002_xls()
    if src is None or not src.is_file():
        pytest.skip("missing *第二教学实践楼002.xls")
    json_out = tmp_path / "teaching002.json"
    imported = _run(["import", str(src), "--out", str(json_out)])
    assert imported.returncode == 0, imported.stderr or imported.stdout
    data = json.loads(json_out.read_text(encoding="utf-8"))
    codes = [b["code"] for b in _all_bills(data)]
    assert "04B001" in codes, "bill 04B001 missing, got %s (file %s)" % (codes, src)
    nos = [q["no"] for q in _all_quotas(data)]
    assert all(no == "补子目1" or no for no in nos)


def test_import_xls_with_table09_attaches_quotas(tmp_path: Path):
    assert XLS_TABLE09_SUBSTITUTE.is_file(), "missing substitute xls: %s" % XLS_TABLE09_SUBSTITUTE
    json_out = tmp_path / "jianzhu_xls.json"
    imported = _run(["import", str(XLS_TABLE09_SUBSTITUTE), "--out", str(json_out)])
    assert imported.returncode == 0, imported.stderr or imported.stdout
    data = json.loads(json_out.read_text(encoding="utf-8"))
    bills = _all_bills(data)
    quotas = _all_quotas(data)
    assert len(bills) >= 40, "too few bills: %d" % len(bills)
    assert len(quotas) >= 40, "table-09 present, quotas should attach, got %d" % len(quotas)
    assert len(quotas) < 100, "too many quotas, maybe attached 不含风险 copy: %d" % len(quotas)
    for quota in quotas:
        assert Decimal(quota["price"]) == Decimal("0")
        assert Decimal(quota["amount"]) == Decimal("0")
        Decimal(quota["qty"])


def test_import_jianzhu_xlsx_then_price(tmp_path: Path):
    assert XLSX_JIANZHU.is_file(), "missing 建筑工程.xlsx: %s" % XLSX_JIANZHU
    json_out = tmp_path / "jianzhu.json"
    xlsx_out = tmp_path / "jianzhu.xlsx"
    imported = _run(["import", str(XLSX_JIANZHU), "--out", str(json_out), "--system", "jx-2008-2004"])
    assert imported.returncode == 0, imported.stderr or imported.stdout
    data = json.loads(json_out.read_text(encoding="utf-8"))
    assert data.get("system_id") == "jx-2008-2004"
    bills = _all_bills(data)
    quotas = _all_quotas(data)
    assert abs(len(bills) - 48) <= 2, "bills should be about 48, got %d" % len(bills)
    assert len(quotas) >= 40, "quotas should attach, got %d" % len(quotas)
    priced = _run(["price", str(json_out), "--profession", "建筑工程", "--system", "jx-2008-2004", "--out", str(xlsx_out)])
    assert priced.returncode == 0, priced.stderr or priced.stdout
    report = (priced.stdout or "") + "\n" + (priced.stderr or "")
    assert "总造价=" in report
    assert "check=0.00" in report or "check=0" in report
    project, _, _ = project_from_dict(data)
    expected = price_project(project, system_id="jx-2008-2004", profession="建筑工程")
    assert expected.check() == Decimal("0.00")
    assert _read_table04_k(xlsx_out) == expected.total()



def test_price_exits_when_system_missing(tmp_path: Path):
    json_out = tmp_path / "no_system.json"
    json_out.write_text('{"name": "t", "units": []}', encoding="utf-8")
    priced = _run(["price", str(json_out), "--profession", "建筑工程", "--out", str(tmp_path / "out.xlsx")])
    assert priced.returncode == 1
    assert "未绑定体系" in (priced.stderr or "")


def test_price_exits_when_system_mismatches_json(tmp_path: Path):
    json_out = tmp_path / "mismatch.json"
    json_out.write_text(
        '{"name": "t", "units": [], "system_id": "jx-2008-2004"}',
        encoding="utf-8",
    )
    priced = _run(
        ["price", str(json_out), "--system", "jx-2013-2017", "--profession", "建筑工程", "--out", str(tmp_path / "out.xlsx")]
    )
    assert priced.returncode == 1
    err = priced.stderr or ""
    assert "不一致" in err
    assert "jx-2013-2017" in err
    assert "jx-2008-2004" in err


def test_import_2024_system_forces_pending_status(tmp_path: Path):
    src = tmp_path / "tiny.xlsx"
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "表-08 分部分项工程和单价措施项目清单与计价表"
    ws["A1"] = "工程名称：测试工程"
    ws["A3"] = "项目编码"
    ws["B3"] = "项目名称"
    ws["C3"] = "项目特征描述"
    ws["D3"] = "计量单位"
    ws["E3"] = "工程量"
    ws["F3"] = "综合单价"
    ws["G3"] = "综合合价"
    ws["A4"] = "010101001001"
    ws["B4"] = "平整场地"
    ws["C4"] = "土壤类别:一、二类土"
    ws["D4"] = "m2"
    ws["E4"] = 100
    ws["F4"] = 0
    ws["G4"] = 0
    wb.save(src)
    wb.close()
    json_out = tmp_path / "p2024.json"
    imported = _run(["import", str(src), "--out", str(json_out), "--system", "jx-2024-pending", "--no-attach-quotas"])
    assert imported.returncode == 0, imported.stderr or imported.stdout
    data = json.loads(json_out.read_text(encoding="utf-8"))
    assert data["system_id"] == "jx-2024-pending"
    assert data["status"] == "待核实"
