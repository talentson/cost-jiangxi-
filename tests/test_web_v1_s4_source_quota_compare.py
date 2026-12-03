# -*- coding: utf-8 -*-
"""S4-05 编制台：右栏只读对照源表子目与已确认套法。读取 index.html 函数原文，不新开浏览器。"""
from __future__ import annotations

import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
INDEX = BASE / "tools" / "web" / "static" / "index.html"

COMPARE_HELPERS = (
    "v1SourceQuotaCompareDetail",
    "renderV1SourceQuotaCompare",
)

WARNING = "综合工日单价不是官方或审定单价"


def _html() -> str:
    assert INDEX.is_file(), "前端静态页缺失：%s" % INDEX
    return INDEX.read_text(encoding="utf-8")


def _func_src(name: str) -> str:
    html = _html()
    m = re.search(
        r"(?:async )?function %s\(([^)]*)\)\{(.*?)\n\}" % re.escape(name),
        html,
        re.S,
    )
    assert m, "找不到 %s 函数" % name
    return "function %s(%s){%s\n}" % (name, m.group(1), m.group(2))


def _compare_helper_names() -> list[str]:
    html = _html()
    return [n for n in COMPARE_HELPERS if re.search(r"function %s\(" % n, html)]


def _compare_src() -> str:
    """对照区可能在 renderV1Current 或独立 helper 里。"""
    html = _html()
    blob = _func_src("renderV1Current")
    for name in _compare_helper_names():
        blob += "\n" + _func_src(name)
    return blob


def _compare_helper_src() -> str:
    found = _compare_helper_names()
    assert found, "应有独立的源表子目与已确认套法对照函数，避免把含量写成工程量或写回套法"
    return "\n".join(_func_src(n) for n in found)


def test_current_panel_calls_source_quota_compare_after_analysis():
    cur = _func_src("renderV1Current")
    found = [n for n in _compare_helper_names() if n in cur]
    assert found, "renderV1Current 应调用源表子目与已确认套法对照"
    i_a = cur.find("v1SourceAnalysisDetail")
    assert i_a >= 0, "选中详情应先展示源表分析块"
    i_c = min(cur.find(n) for n in found)
    assert i_c > i_a, "对照区应在源表分析块之后，保持既有构成/子目/分析顺序"


def test_compare_shows_source_item_beside_confirmed_quota():
    src = _compare_helper_src()
    assert "source_quotas" in src, "对照须读取源表子目 source_quotas"
    assert re.search(r"\bquotas\b", src), "对照须读取已确认套法 quotas"
    for lab in ("编号", "名称", "工程量"):
        assert lab in src, "源表子目对照缺少 %s" % lab
    assert "已确认套法" in src
    assert "数量" in src, "已确认套法数量须标成「数量」，不得与源表工程量混用"
    assert "源表子目" in src
    # 并排或按编号对齐，让用户能看出编号是否一致
    assert "编号一致" in src or "一致" in src
    assert re.search(r"\.no", src), "应按编号对齐或展示编号"


def test_compare_lists_hanliang_separately_not_as_dinge_qty():
    """分析表含量另列，不得标成定额工程量，也不得写入套法数量。"""
    src = _compare_helper_src()
    assert "含量" in src
    assert "定额工程量" not in src
    assert "source_analysis" in src, "含量应来自源表分析，不得写入套法"
    # 含量不得被写进套法字段
    assert "bill.quotas =" not in src
    assert "quotas.push" not in src
    assert "v1PutQuotas" not in src
    assert re.search(r"\bquotas\s*=", src) is None
    assert re.search(r"\.(no|name|qty)\s*=(?!=)", src) is None, "对照只读，不得改写编号/名称/数量"


def test_compare_preserves_empty_states_and_does_not_invent_rows():
    src = _compare_helper_src()
    assert "无源表子目" in src
    assert "无源表分析" in src
    # 不编造子目：只遍历已有数组，不写死样例编号或占位套法
    assert "1-134" not in src
    assert "010101001005" not in src
    assert "合盛路" not in src
    assert re.search(r"source_quotas\s*\|\|\s*\[\]", src) or "source_quotas" in src


def test_compare_is_readonly_and_does_not_price():
    src = _compare_helper_src()
    blob = _compare_src()
    assert "v1Price(" not in blob
    assert "/price" not in src
    assert "v1PutQuotas" not in blob
    assert "bill.quotas =" not in blob
    assert "quotas.push" not in blob
    assert "只读" in src or "不写入" in src
    assert "不自动组价" in src or "不组价" in src


def test_compare_does_not_flatten_rounding_or_promote_day_rates():
    src = _compare_helper_src()
    html = _html()
    assert "数字未改" in html or "分位差" in _func_src("v1SourceQuotasDetail")
    assert "91" not in src
    assert "102" not in src
    assert "官方或审定单价" not in src or src.count("不是官方或审定") >= src.count("官方或审定单价")
    assert "官方单价" not in src
    assert "审定单价" not in src
    assert WARNING in html
    assert WARNING in _func_src("v1SourceAnalysisDetail")
