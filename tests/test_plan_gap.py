# -*- coding: utf-8 -*-
"""组价缺口清单：脚本可跑、报告有数据。"""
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
    assert "缺口合计" in text
