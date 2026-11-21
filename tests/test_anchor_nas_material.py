# -*- coding: utf-8 -*-
"""量纲回归：材料费对齐**层1 定额价口径**，且远离「÷系数」口径。

两层锚（测试侧 2026-11-19 建立，`tools\\qa\\qa_material_two_tier_anchor.py`）：

    层1 定额价  Σ(库内定额费 × 源件数量 × 清单量)   人工 21,882.92 ｜ 材料 116,312.37 ｜ 机械 11,240.62
    层2 市场价  Σ(源件表-09 合价 × 清单量)        人工 64,910.94 ｜ 材料 166,119.97 ｜ 机械 19,438.67
              层2 − 层1 ＝ 价差（材料 49,807.59）

**引擎对齐的是层1**（两者同为定额价口径）。此前把 `116,319.97` 当锚却标成「源件表-09 材料费」，
数值近似层1（差 7.60），错在标签：下游会拿它去比层2 的市场价，差 30% 就被读成缺陷。
容差 ±1.5%：残差来自缺 3 条挂接（B5-259×2、B1-1×1），等合并规则定下来再收紧。
"""
import json
import os
import subprocess
import sys
from decimal import Decimal

import pytest

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, "tools"))

from tools.engine import pricing                         # noqa: E402
from tools.pricing_cli import project_from_dict           # noqa: E402

SAMPLE = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")
CLI = os.path.join(WS, "tools", "pricing_cli.py")


@pytest.mark.skipif(not os.path.exists(SAMPLE), reason="缺 nas 样本")
def test_material_uses_quota_units_not_divided(tmp_path):
    dst = tmp_path / "p.json"
    r = subprocess.run([sys.executable, CLI, "import", SAMPLE, "--out", str(dst)],
                       cwd=WS, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stderr[-400:]
    proj, _cal, _st = project_from_dict(json.loads(dst.read_text(encoding="utf-8")))

    res = pricing.price_project(proj, system_id="jx-2008-2004", profession="建筑工程")
    dim = pricing.dimension_check(proj)
    by_qty = Decimal(dim["by_qty"]["material"])
    by_div = Decimal(dim["by_qty_over_factor"]["material"])
    assert by_qty > by_div * Decimal("1.5"), (by_qty, by_div)   # 两个口径确实可区分

    d_qty = abs(res.material - by_qty)
    d_div = abs(res.material - by_div)
    assert d_qty < d_div / Decimal("10"), (
        "材料费 %s 更接近 ÷系数口径 %s（差 %s）而不是 Σ(费×qty) %s（差 %s）——÷系数 疑似回潮"
        % (res.material, by_div, d_div, by_qty, d_qty))

    # 层1 定额价口径外部锚（±1.5%）：同口径才可比，层2 的市场价 166,119.97 不可用于本条
    anchor_l1 = Decimal("116312.37")
    dev = abs(res.material - anchor_l1) / anchor_l1 * 100
    assert dev <= Decimal("1.5"), (
        "材料 %s 偏离层1 锚 %s 达 %.2f%%（超 1.5%%）：先查 ÷系数 是否回潮、再查挂接是否少了 3 条"
        % (res.material, anchor_l1, dev))
