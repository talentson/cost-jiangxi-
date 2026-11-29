# -*- coding: utf-8 -*-
"""组价缺口清单：脚本可跑、报告有数据。"""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "reference" / "组价缺口清单.md"


def test_plan_gap_report():
    if not (ROOT / "out" / "sjms_quota.sqlite").is_file():
        import pytest
        pytest.skip("缺参考库")
    r = subprocess.run([sys.executable, "-B", "-X", "utf8",
                        str(ROOT / "tools" / "engine" / "plan_gap.py")],
                       capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT), timeout=600)
    assert r.returncode == 0, r.stderr
    text = OUT.read_text(encoding="utf-8")
    assert "缺口合计 **460** 条，涉及 **17** 章" in text
    normalized = re.sub(r"^- 生成时间：.*$", "- 生成时间：<IGNORED>", text, flags=re.M)
    assert hashlib.sha256(normalized.encode("utf-8")).hexdigest() == (
        "5784f7709764c1ef7f436c338c18bdb7bd16193e452509d26460c5901e331e3a"
    )


def test_plan_gap_report_loads_base_once(tmp_path, monkeypatch):
    import sqlite3
    from tools.engine import plan_gap, plan_price

    db = tmp_path / "quota.sqlite"
    out = tmp_path / "gap.md"
    con = sqlite3.connect(db)
    con.executescript(
        """
        CREATE TABLE std13_bill(项目编码 TEXT, 项目名称 TEXT);
        CREATE TABLE quota(编号 TEXT, 编号2 TEXT, 基价 REAL);
        CREATE TABLE bill_quota_ref_all(
            清单编码 TEXT, 定额编号 TEXT, 定额名称 TEXT,
            含量 REAL, 折算含量 REAL, 来源文件 TEXT
        );
        INSERT INTO std13_bill VALUES('010101','有方案'),('010102','无方案');
        INSERT INTO quota VALUES('A', NULL, 10);
        INSERT INTO bill_quota_ref_all VALUES('010101','A','人工','1','1','S1');
        """
    )
    con.commit()
    con.close()

    calls = []
    original = plan_price.load_base

    def counted(con):
        calls.append(1)
        return original(con)

    monkeypatch.setattr(plan_price, "load_base", counted)
    monkeypatch.setattr(plan_gap, "DB", str(db))
    monkeypatch.setattr(plan_gap, "OUT", str(out))

    assert plan_gap.main() == 0
    assert len(calls) == 1
    assert "缺口合计 **1** 条，涉及 **1** 章" in out.read_text(encoding="utf-8")
