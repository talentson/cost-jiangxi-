# -*- coding: utf-8 -*-
"""两版对比：少一半工程量时审减 = 单价×差额，且 Σ逐条=合计差。"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.engine.audit_diff import diff_projects  # noqa: E402


def _mk(tmp_path, name, qty):
    d = tmp_path / name
    d.mkdir()
    con = sqlite3.connect(d / "project.db")
    con.execute("CREATE TABLE boq_item(id INTEGER PRIMARY KEY, code TEXT, name TEXT, unit TEXT, qty REAL)")
    con.execute("CREATE TABLE boq_subitem(id INTEGER PRIMARY KEY, item_id INT, quota_code TEXT)")
    i = con.execute("INSERT INTO boq_item(code,name,unit,qty) VALUES('010101003001','挖基础土方','m3',?)",
                    (qty,)).lastrowid
    con.execute("INSERT INTO boq_subitem(item_id,quota_code) VALUES(?, '1-135')", (i,))
    con.commit(); con.close()
    return d


def test_diff_balanced_and_positive(tmp_path):
    s = _mk(tmp_path, "send", 10)
    a = _mk(tmp_path, "audit", 5)
    r = diff_projects(str(s), str(a))
    assert r["balanced"] is True, r
    assert float(r["diff_sum"]) > 0


def test_name_based_pairing_when_codes_differ(tmp_path):
    s = _mk(tmp_path, "send2", 10)
    a = _mk(tmp_path, "audit2", 5)
    # 改 audti 侧编码，名称保持一致
    import sqlite3
    con = sqlite3.connect(a / "project.db")
    con.execute("UPDATE boq_item SET code='010101003002'")
    con.commit(); con.close()
    r = diff_projects(str(s), str(a))
    assert any(row["basis"] == "名称≈" for row in r["rows"]), r["rows"]
    assert r["balanced"] is True
