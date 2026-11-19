# -*- coding: utf-8 -*-
"""取费追溯：分部分项+措施+规费+税金 = 总造价（差 ≤0.01）。"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "out" / "proj2017_demo"


def test_fee_trace_balances():
    if not (DEMO / "project.db").is_file():
        import pytest
        pytest.skip("缺 proj2017_demo")
    r = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "tools" / "cli.py"),
                        "fee-trace", "--dir", str(DEMO)],
                       capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "校验：Σ组成项" in r.stdout
    assert "与总造价差 0.00" in r.stdout
