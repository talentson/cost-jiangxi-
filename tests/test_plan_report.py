# -*- coding: utf-8 -*-
"""组价方案表：房建清单应出历史套法，市政清单应显示「无历史套法」。"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, r"D:\dsh\计价软件")
from tools.engine.plan_report import build  # noqa: E402


def _mk(tmp_path: Path, code: str) -> Path:
    d = tmp_path / "proj"
    d.mkdir()
    con = sqlite3.connect(d / "project.db")
    con.execute("CREATE TABLE boq_item(id INTEGER PRIMARY KEY, code TEXT, name TEXT, unit TEXT, qty REAL)")
    con.execute("INSERT INTO boq_item(code,name,unit,qty) VALUES(?,?,?,?)",
                (code, "挖基础土方", "m3", 10))
    con.commit()
    con.close()
    return d


def test_plan_report_building_code_has_plans(tmp_path):
    d = _mk(tmp_path, "010101003001")
    out, st = build(str(d))
    assert Path(out).is_file()
    assert st["bills"] == 1 and st["have"] == 1, st


def test_plan_report_municipal_code_has_none(tmp_path):
    d = _mk(tmp_path, "040101001001")
    out, st = build(str(d))
    assert st["have"] == 0, st
