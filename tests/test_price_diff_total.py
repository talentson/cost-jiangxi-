# -*- coding: utf-8 -*-
"""价差：单条对 + **全表合计对**（Chief 2026-11-19：不能只验单条）。

外部锚：源件附表-03（数据侧落成 `out\\价差\\附表03_市场价样本.csv`，40 行）
        合价合计 126,472.75，与表-04「三 其他项目/价差」差 0.00。
单条锚：综合工日 1,439.685 × (60 − 23.5) = 52,548.52。

注：本判据的两侧是「引擎算」vs「源件附表-03 合计」。样本 CSV 是数据侧从源件抽的，
按外部锚三条件它属 ②「非本项目产出」的转引——出处在源件附表-03，路径可指，
行号待数据侧补齐；在此之前它是**目前可得的最强锚**，但不能声称「一手行号已核」。
"""
import os
from decimal import Decimal

import pytest

from tools.engine.price_diff import DiffLine, check_total, compute, load_附表03

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV = os.path.join(WS, "out", "价差", "附表03_市场价样本.csv")
ANCHOR_TOTAL = Decimal("126472.75")


def test_single_line_anchor():
    """综合工日：源件合价 52,548.52；自算 52,548.50（差 0.02，取整顺序不同）。"""
    ln = DiffLine(name="综合工日", qty=Decimal("1439.685"),
                  base_price=Decimal("23.5"), market_price=Decimal("60"),
                  source_amount=Decimal("52548.52"))
    assert ln.amount() == Decimal("52548.52")          # 对账口径＝源件合价
    assert ln.computed_amount() == Decimal("52548.50")  # 自算，差 0.02


@pytest.mark.skipif(not os.path.exists(CSV), reason="缺附表-03 样本")
def test_whole_table_matches_anchor():
    """全表 40 行合计必须 == 126,472.75；单条对而合计错说明漏行或串行。"""
    res = load_附表03(CSV)
    assert len(res.lines) == 40, len(res.lines)
    ok, diff = check_total(res, ANCHOR_TOTAL)
    assert ok, "合计差 %s（本侧 %s vs 锚 %s）" % (diff, res.total(), ANCHOR_TOTAL)


@pytest.mark.skipif(not os.path.exists(CSV), reason="缺附表-03 样本")
def test_total_check_can_fail():
    """反向：少一行必须判红（证明这条判据不是恒真）。"""
    res = load_附表03(CSV)
    res.lines.pop()
    ok, diff = check_total(res, ANCHOR_TOTAL)
    assert not ok and diff < 0, (ok, diff)


def test_pending_price_does_not_enter_total():
    """无市场价的条目进「待询价」，不进合计——不许当 0 静默加进去。"""
    lines = [
        DiffLine(name="甲", qty=Decimal("10"), base_price=Decimal("5"), market_price=Decimal("7")),
        DiffLine(name="乙", qty=Decimal("10"), base_price=Decimal("5"), market_price=None),
    ]
    res = compute(lines)
    assert res.total() == Decimal("20.00")
    assert res.pending == ["乙"]
