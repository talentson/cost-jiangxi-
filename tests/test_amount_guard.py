# -*- coding: utf-8 -*-
"""「缺源不得判 PASS」的反向验收：用 19#楼室外钢梯造一个假绿用例并证明它被抓。

写域：tests/（计价测试）。判据实现在 tools/qa/amount_gate.py。

这条测试要证明的不是「数据对不对」，而是**判据本身会不会假绿**：
  - 源件金额列全空 → 对账终态必须是 UNVERIFIED，写成 PASS 就是假绿；
  - 假绿探测器必须把那个 PASS 抓出来（否则它只是一句口号）。

19#楼钢梯是天然夹具：5 条清单、金额 c7–c10 一格值都没有。
"""
import os
import sys

import pytest

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WS, "tools", "import_"))
sys.path.insert(0, os.path.join(WS, "tools", "qa"))

import gbq_xls                                    # noqa: E402
import amount_gate                                # noqa: E402

STEEL_STAIR = os.path.join(
    WS, "out", "gbq4_export", "19#楼室外钢梯", "19#楼室外钢梯", "19#楼室外钢梯.xls")
XIANGHU_011 = os.path.join(
    WS, "out", "gbq4_export",
    "1景德镇陶瓷大学湘湖校区扩建工程设计采购施工总承包市政配套工程012",
    "景德镇陶瓷大学湘湖校区扩建工程设计采购施工总承包市政配套工程011",
    "景德镇陶瓷大学湘湖校区扩建工程设计采购施工总承包市政配套工程011.xls")


REAL = {"steel_stair": STEEL_STAIR, "xianghu_011": XIANGHU_011}


def _rows(path):
    if not os.path.isfile(path):
        pytest.skip("真实件缺失，无法判：%s" % path)
    return gbq_xls.to_rows(gbq_xls.read_xls(path))[0]


# ── ① 缺源事实：金额列非空格数 = 0 ──────────────────────────
@pytest.mark.parametrize("name", ["steel_stair", "xianghu_011"])
def test_amount_cells_are_empty_count_zero(name):
    rows = _rows(REAL[name])
    assert amount_gate.amount_filled_count(rows) == 0, \
        "%s 的金额列出现值，缺源前提不成立，验收口径需更新" % name


# ── ② 缺源不得判 PASS ──────────────────────────────────────
@pytest.mark.parametrize("name", ["steel_stair", "xianghu_011"])
def test_empty_amount_must_be_unverified(name):
    rows = _rows(REAL[name])
    assert amount_gate.reconcile_verdict(rows) == "UNVERIFIED", \
        "%s 无金额列，对账终态必须是 UNVERIFIED" % name


# ── ③ 假绿探测器必须真的抓得住 ──────────────────────────────
def test_fake_green_is_detected_on_steel_stair():
    """造一个假绿：无金额列却判 PASS —— 探测器必须返回 True。"""
    rows = _rows(STEEL_STAIR)
    fake_verdict = "PASS"                       # 假绿：空集合相等，看起来「对上」
    assert amount_gate.is_fake_green(fake_verdict, rows) is True, \
        "假绿探测器失灵：无金额列判 PASS 却未被抓"


def test_fake_green_detector_rejects_legit_verdicts():
    """反向：UNVERIFIED / FAIL 都不该被当成假绿（探测器不能见谁咬谁）。"""
    rows = _rows(STEEL_STAIR)
    for v in ("UNVERIFIED", "FAIL", ""):
        assert amount_gate.is_fake_green(v, rows) is False, "%r 被误判为假绿" % v


# ── ④ 表头三行（给数据侧 detect_header 的实测依据）──────────
@pytest.mark.parametrize("name", ["steel_stair", "xianghu_011"])
def test_header_is_three_rows(name):
    """实测三行表头（0-based [3,4,5]，即肉眼第 4/5/6 行）：金额区跨两行合并。

    数据侧 `boq_xlsx.detect_header` 现在 `header_rows` 记 2 —— 金额列一旦有值就会读错列位。
    本条把实测行号固定下来：若源件改版，这里会红，逼着同步（而不是悄悄读错列）。
    """
    rows = _rows(REAL[name])
    hdr = amount_gate.header_rows(rows)
    assert len(hdr) == 3, "%s 表头行数实测 %d（%s），基线是 3" % (name, len(hdr), hdr)
    assert hdr == [3, 4, 5], "%s 表头行号实测 %s，基线是 [3,4,5]（0-based）" % (name, hdr)
    # 三行的分工：第 1 行出「金额（元）」、第 2 行出「综合单价/合价/其中」、第 3 行出「暂估价」
    assert "金额（元）" in [str(v).strip() for v in rows[3]]
    assert {"综合单价", "合价", "其中"} <= {str(v).strip() for v in rows[4]}
    assert "暂估价" in [str(v).strip() for v in rows[5]]
