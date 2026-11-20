# -*- coding: utf-8 -*-
"""一键导出包：三张表（清单/方案/体检）与工程数据同源。"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, r"D:/dsh/计价软件")
import openpyxl
from tools.engine.export_pack import export_pack


def _mk(tmp_path: Path) -> Path:
    d = tmp_path / "proj"
    d.mkdir()
    con = sqlite3.connect(d / "project.db")
    con.execute("CREATE TABLE project(id INTEGER PRIMARY KEY, name TEXT)")
    con.execute("INSERT INTO project(name) VALUES('测试工程')")
    con.execute("CREATE TABLE boq_item(id INTEGER PRIMARY KEY, code TEXT, name TEXT, unit TEXT, qty REAL)")
    con.execute("INSERT INTO boq_item(code,name,unit,qty) VALUES('010101003001','挖基础土方','m3',10)")
    con.execute("INSERT INTO boq_item(code,name,unit,qty) VALUES('040101001001','挖一般土方','m3',5)")
    con.commit()
    con.close()
    return d


def test_export_pack_has_three_sheets(tmp_path):
    d = _mk(tmp_path)
    out = export_pack(str(d))
    assert Path(out).is_file()
    wb = openpyxl.load_workbook(out)
    assert wb.sheetnames[:3] == ["清单", "组价方案", "体检"]
    assert "取费依据" in wb.sheetnames
    ws = wb["清单"]
    assert ws.max_row == 3  # 表头 + 2 条清单
    assert wb["组价方案"].max_row >= 2


def test_export_pack_sheet_subset(tmp_path):
    """只出指定表：清单 + 取费依据。"""
    d = _mk(tmp_path)
    out = export_pack(str(d), sheets=("清单", "取费依据"), profession="建筑工程")
    wb = openpyxl.load_workbook(out)
    assert wb.sheetnames == ["清单", "取费依据"], wb.sheetnames
