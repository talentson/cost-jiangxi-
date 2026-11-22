# -*- coding: utf-8 -*-
"""回归：各专业都能从生产层取到候选，且四个专业 Top3 内应有真实基价。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "_pylibs2"))

import pytest  # noqa: E402

DB = ROOT / "out" / "sjms_quota.sqlite"


def _suggest():
    from tools.engine.quota_suggest import suggest
    return suggest


@pytest.mark.parametrize("code,name,unit,allow_empty", [
    ("010401001", "砖基础", "m3", False),
    ("030404017", "配电箱", "台", False),
    ("040101001", "挖一般土方", "m3", False),
    ("050101001", "伐树", "株", False),
])
def test_profession_has_candidates(code, name, unit, allow_empty):
    if not DB.is_file():
        pytest.skip("缺库")
    rows = _suggest()(code, name, k=3, unit_hint=unit)
    if allow_empty:
        return
    assert rows, f"{code} 无候选"
    assert any(r.base and r.base > 0 for r in rows), \
        f"{code} Top3 无真实基价：{[(r.name[:10], r.base) for r in rows]}"
