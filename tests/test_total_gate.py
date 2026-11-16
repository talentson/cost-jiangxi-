# -*- coding: utf-8 -*-
"""总造价防编造门禁的验收用例：红（编造常量）、绿（真实件）、红（无源骨架被塞常量）。

写域：tests/（计价测试）。判据实现在 tools/qa/total_gate.py。

三个夹具都是**真实的**，不是空想：
  red_poc        —— 按 Chief 查到的 PoC 形态复刻：O=40,000 由 20,000+15,000 常量组成，
                    单价措施费 2,000，total=62,399.63。这类 payload 必须判 FAIL。
  green_direct   —— 白改黑-丰源路真实 direct_fee.json（O=0、全部 source 有据、下浮口径自洽）。
  red_skeleton   —— 19#钢梯骨架件（无金额）的形态：明细齐全、O 无源却被塞成 20000。
"""
import json
import os
import sys

import pytest

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WS, "tools", "qa"))

import total_gate  # noqa: E402

DIRECT_FEE = os.path.join(WS, "out", "projects", "real", "白改黑-丰源路", "out", "direct_fee.json")


# ── 夹具 ──────────────────────────────────────────────────
def _red_poc():
    """复刻 PoC 编造形态（数字取自 Chief 核查的现场）。"""
    return {
        "rows": [
            {"费用代号": "一", "名称": "分部分项工程费", "金额": "13857.28", "source": "computed"},
            {"费用代号": "二", "名称": "措施项目费", "金额": "2000", "source": "constant"},
            {"费用代号": "三", "名称": "其他项目费", "金额": "40000", "source": "constant"},
            {"费用代号": "七", "名称": "工程总造价", "金额": "62399.63", "source": "computed"},
        ],
        "O": "40000",
        "M": "2000",
        "total": "62399.63",
        "缺证清单": [],
    }


def _green_direct():
    if not os.path.isfile(DIRECT_FEE):
        pytest.skip("真实 direct_fee.json 缺失，无法判：%s" % DIRECT_FEE)
    return json.load(open(DIRECT_FEE, encoding="utf-8"))


def _red_skeleton():
    """骨架件（无金额）形态：明细给齐，其他项目费被塞 20000。"""
    return {
        "rows": [
            {"费用代号": "一", "名称": "分部分项工程费", "金额": "0.00", "source": "computed"},
            {"费用代号": "二", "名称": "措施项目费", "金额": "0.00", "source": "computed"},
            {"费用代号": "三", "名称": "其他项目费", "金额": "20000", "source": "constant"},
            {"费用代号": "七", "名称": "工程总造价", "金额": "20000", "source": "computed"},
        ],
        "O": "20000",
        "total": "20000",
        "缺证清单": [],
    }


# ── 红 ────────────────────────────────────────────────────
def test_poc_constants_are_rejected():
    """PoC 的 20000/15000/2000 必须被抓，且 total 不许放行。"""
    r = total_gate.check(_red_poc())
    assert r["verdict"] == "FAIL", "编造常量未被拦：%s" % r
    codes = {f["code"] for f in r["findings"]}
    assert "C2_FAKE_CONSTANT" in codes, "常量黑名单没命中：%s" % r["findings"]
    vals = " ".join(f["值"] for f in r["findings"])
    assert "2000" in vals or "20000" in vals or "40000" in vals


def test_skeleton_with_injected_constant_is_rejected():
    """无源骨架件被塞 20000 → FAIL（这正是本轮 P0 的形状）。"""
    r = total_gate.check(_red_skeleton())
    assert r["verdict"] == "FAIL", "无源 20000 未被拦：%s" % r
    assert any(f["code"] == "C2_FAKE_CONSTANT" for f in r["findings"])
    assert any(f["code"] == "C3_UNSOURCED_NONZERO" for f in r["findings"])


# ── 绿 ────────────────────────────────────────────────────
def test_real_direct_fee_passes():
    """真实件必须 PASS —— 门禁不能见谁咬谁（尤其别把下浮口径判成错）。"""
    p = _green_direct()
    r = total_gate.check(p)
    assert r["verdict"] == "PASS", "真实件被误红：%s" % r["findings"]
    # 同时钉住口径：Σ明细 是下浮前，total 是下浮后
    assert total_gate.D(r["复算"]["Σ明细"]) == total_gate.D(p["下浮前总造价"])
    assert total_gate.D(r["复算"]["Σ明细"]) != total_gate.D(p["total"])


def test_unsourced_zero_is_allowed():
    """无源但为 0 是合法的（骨架件正常形态）——不许因为「无源」两个字判红。"""
    p = {
        "rows": [
            {"费用代号": "一", "名称": "分部分项工程费", "金额": "0.00", "source": "computed"},
            {"费用代号": "三", "名称": "其他项目费", "金额": "0.00", "source": "copied_from_source"},
            {"费用代号": "七", "名称": "工程总造价", "金额": "0.00", "source": "computed"},
        ],
        "O": "0",
        "total": "0.00",
        "缺证清单": [{"名称": "其他项目费", "依据": "源行为空→0"}],
    }
    r = total_gate.check(p)
    assert r["verdict"] == "PASS", r["findings"]


# ── 下浮口径（口径陷阱回归）────────────────────────────────
def test_discount_mismatch_is_caught():
    """total 与「下浮前−下浮额」不符 → 抓（防止有人改了 total 却不动下浮）。"""
    p = _green_direct()
    p = dict(p)
    p["下浮额"] = total_gate.D(p["下浮额"]) + total_gate.D("100")
    r = total_gate.check(p)
    assert r["verdict"] == "FAIL"
    assert any(f["code"] == "C1B_DISCOUNT_MISMATCH" for f in r["findings"])
