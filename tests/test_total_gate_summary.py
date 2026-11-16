# -*- coding: utf-8 -*-
"""C4「明细不得替代汇总」的验收用例（Chief 2026-11-16 派工）。

写域：tests/（计价测试）。判据：tools/qa/total_gate.py::check(payload, summary=...)

背景：引擎把「单价措施费」从常量 2,000 改成 `Σ measure_item = 186,875.77`，
而 `project_summary` 里「单价措施项目清单计价合计」金额为**空**（按契约应 0 + 缺源）。
两者差 71,054.12，恰等于「安全文明施工措施费」—— 明细重复计入了汇总已含的那笔。

组规：金额汇总一律取 project_summary 汇总行；明细只用于判「能否复算」，不得替代汇总金额。
"""
import os
import sys

import pytest

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WS, "tools", "qa"))

import total_gate  # noqa: E402

DB = os.path.join(WS, "out", "projects", "real", "白改黑-丰源路", "project.db")


def _summary():
    if not os.path.isfile(DB):
        pytest.skip("project_summary 夹具库缺失：%s" % DB)
    s = total_gate.load_summary(DB)
    assert "单价措施项目清单计价合计" in s, "夹具库缺汇总标签：%s" % s
    return s


def _payload(**kw):
    p = {
        "rows": [
            {"费用代号": "一", "名称": "分部分项工程费", "金额": "5312603.25", "source": "copied_from_source"},
            {"费用代号": "三", "名称": "措施项目费", "金额": "70512.86", "source": "copied_from_source"},
            {"费用代号": "四", "名称": "其他项目费", "金额": "0.00", "source": "copied_from_source"},
            {"费用代号": "五", "名称": "规费", "金额": "114362.27", "source": "copied_from_source"},
            {"费用代号": "六", "名称": "税金", "金额": "494773.05", "source": "computed"},
            {"费用代号": "七", "名称": "工程总造价", "金额": "5662677.60", "source": "computed"},
        ],
        "M": "70512.86",
        "O": "0",
        "total": "5662677.60",
        "下浮前总造价": "5992251.43",
        "下浮额": "329573.83",
        "缺证清单": [{"名称": "其他项目费"}, {"名称": "措施项目费"}],
    }
    p.update(kw)
    return p


# ── 红：明细替代汇总 ─────────────────────────────────────
def test_measure_item_sum_rejected_when_summary_blank():
    """B = Σ measure_item = 186,875.77，而汇总行为空 → 必须 FAIL 并点名 C4。"""
    s = _summary()
    assert s["单价措施项目清单计价合计"] is None, \
        "夹具前提变了：汇总行不再是空值（%r），本用例需重设计" % (s["单价措施项目清单计价合计"],)
    r = total_gate.check(_payload(B="186875.77"), summary=s)
    assert r["verdict"] == "FAIL"
    c4 = [f for f in r["findings"] if f["code"] == "C4_DETAIL_SUBSTITUTES_SUMMARY"]
    assert c4, "明细替代汇总未被抓：%s" % r["findings"]
    assert "单价措施项目清单计价合计" in c4[0]["msg"]


def test_other_items_constant_rejected_even_with_summary():
    """O = 40,000（PoC 常量）且汇总行为空 → C2/C3/C4 至少一条命中。"""
    s = _summary()
    r = total_gate.check(_payload(O="40000"), summary=s)
    assert r["verdict"] == "FAIL"
    codes = {f["code"] for f in r["findings"]}
    assert codes & {"C2_FAKE_CONSTANT", "C3_UNSOURCED_NONZERO", "C4_DETAIL_SUBSTITUTES_SUMMARY"}


# ── 绿：汇总行空 → 0 + 缺源 ────────────────────────────────
def test_blank_summary_with_zero_passes():
    """汇总行为空时，只要值是 0 并标了缺源，就该 PASS —— 这是契约规定的正确做法。"""
    s = _summary()
    r = total_gate.check(_payload(B="0", O="0"), summary=s)
    assert r["verdict"] == "PASS", r["findings"]
    assert r["汇总对照"]["B"]["应得"] == "0"
    assert r["汇总对照"]["B"]["汇总"] is None


def test_measure_total_matches_summary():
    """M 与「措施项目合计」一致 → 不误红。"""
    s = _summary()
    r = total_gate.check(_payload(), summary=s)
    assert r["verdict"] == "PASS", r["findings"]


# ── 边界：不给 summary 时 C4 不判，但要如实说「未判」 ────────
def test_without_summary_c4_is_unjudged_not_passed():
    r = total_gate.check(_payload(B="186875.77"))
    assert r["汇总对照"] == "未提供 project_summary（C4 未判）", \
        "没给 summary 时必须明说未判，不能默默算过"
