# -*- coding: utf-8 -*-
"""2017 口径审减对比：两版数量不同 → 差额 = 送审−审定，且 Σ逐条 校验通过。"""
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "cli.py"


def _run(args):
    return subprocess.run([sys.executable, "-X", "utf8", str(CLI)] + args,
                          capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))


def _mk(tmp_path: Path, name: str, qty: float) -> Path:
    d = tmp_path / name
    assert _run(["init", "--dir", str(d), "--name", name, "--boq", "2013", "--tax", "一般"]).returncode == 0
    con = sqlite3.connect(d / "project.db")
    item_id = con.execute("insert into boq_item(code,name,unit,qty) values(?,?,?,?)",
                          ("041001001001", "拆除路面", "m2", qty)).lastrowid
    con.execute("insert into boq_subitem(item_id,quota_code) values(?,?)", (item_id, "1-135"))
    con.commit()
    con.close()
    return d


def test_audit_2017_diff_matches_quantity_change(tmp_path):
    send = _mk(tmp_path, "send", 10)
    audit = _mk(tmp_path, "audit", 5)
    r = _run(["audit-2017", "--send", str(send), "--audit", str(audit)])
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "CHECK_SUM=PASS" in r.stdout
    # 1-135 基价 515.58 / 100 = 5.1558 每 m²；10 m² − 5 m² = 5 m² → 25.78
    assert "25.78" in r.stdout, r.stdout


def test_audit_2017_writes_xlsx(tmp_path):
    send = _mk(tmp_path, "s2", 10)
    audit = _mk(tmp_path, "a2", 5)
    r = _run(["audit-2017", "--send", str(send), "--audit", str(audit)])
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "AUDIT_XLSX=" in r.stdout
    out = audit / "out" / "审减对比_2017.xlsx"
    assert out.is_file(), r.stdout
    import openpyxl
    ws = openpyxl.load_workbook(out).active
    assert ws.max_row >= 2
