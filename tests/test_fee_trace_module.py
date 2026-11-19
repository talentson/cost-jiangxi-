# -*- coding: utf-8 -*-
"""fee_trace 模块：层级齐全、Σ=总造价。"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.engine.fee_trace import fee_trace  # noqa: E402


def test_trace_structure_and_balance():
    d = ROOT / "out" / "proj2017_demo"
    if not (d / "project.db").is_file():
        pytest.skip("缺 proj2017_demo")
    t = fee_trace(str(d))
    names = [i["name"] for i in t["items"]]
    assert names == ["分部分项工程费", "措施项目费", "规费", "税金"]
    assert t["balanced"] is True, t
    for i in t["items"]:
        assert i["amount"] and i["note"]
