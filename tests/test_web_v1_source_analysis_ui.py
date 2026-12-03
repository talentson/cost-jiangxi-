# -*- coding: utf-8 -*-
"""阶段 4.4.3：编制台页面展示源表分析。读取 index.html 函数原文，不新开浏览器。"""
from __future__ import annotations

import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
INDEX = BASE / "tools" / "web" / "static" / "index.html"

SOURCE_ANALYSIS_HELPERS = (
    "v1SourceAnalysisDetail",
    "renderV1SourceAnalysis",
)

WARNING = "源表分析，不是本软件组价结果；综合工日单价不是官方或审定单价"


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


def _analysis_detail_src() -> str:
    """源表分析展示可能在 renderV1Current 或独立 helper 里。"""
    html = _html()
    blob = _func_src("renderV1Current")
    for name in SOURCE_ANALYSIS_HELPERS:
        if re.search(r"function %s\(" % name, html):
            blob += "\n" + _func_src(name)
    return blob


def _analysis_helper_src() -> str:
    html = _html()
    found = [n for n in SOURCE_ANALYSIS_HELPERS if re.search(r"function %s\(" % n, html)]
    assert found, "应有独立的源表分析展示函数，避免与源表子目工程量口径写混"
    return "\n".join(_func_src(n) for n in found)


def test_bills_table_has_source_analysis_column():
    table = _func_src("renderV1BillsTable")
    for col in ("编码", "名称", "单位", "数量", "套法", "源表构成", "源表子目", "源表分析", "源表金额"):
        assert col in table, "清单表缺少列 %s" % col
    assert "已导入" in table
    assert "无" in table
    assert "source_analysis_present" in table or "source_analysis_quota_count" in table
    for lab in ("人工费", "材料费", "机械费", "管理费", "利润", "总价措施", "规费", "增值税", "管理费和利润", "税金"):
        assert lab not in table, "清单表不应展开构成：%s" % lab


def test_bills_table_does_not_dump_source_analysis_object():
    table = _func_src("renderV1BillsTable")
    assert "day_rate_labels" not in table
    assert "unit_rates" not in table
    assert "overhead_and_profit" not in table
    assert "source_analysis_present" in table or "source_analysis_quota_count" in table
    for m in re.finditer(r"source_analysis(?!_present|_quota_count)", table):
        nxt = table[m.end():m.end() + 200]
        assert ".map(" not in nxt, "清单表不应展开 source_analysis 对象"


def test_current_panel_shows_source_analysis_and_source_label():
    cur = _func_src("renderV1Current")
    blob = _analysis_detail_src()
    assert WARNING in blob
    assert "无源表分析" in blob
    assert "source_analysis" in blob
    assert "day_rate_labels" in blob
    for lab in ("编号", "名称", "单位", "含量"):
        assert lab in blob, "详情缺少 %s" % lab
    assert "管理费和利润" in blob
    assert "税金" in blob
    assert "v1Price(" not in blob
    assert "/price" not in blob
    assert "v1SourceQuotasDetail" in cur
    assert "推荐套法" in cur or "v1-suggest" in cur
    assert "bill.quotas =" not in blob
    assert "quotas.push" not in blob


def test_source_analysis_detail_comes_after_source_quotas_block():
    cur = _func_src("renderV1Current")
    i_q = cur.find("v1SourceQuotasDetail")
    assert i_q >= 0, "选中详情应先展示源表子目块"
    i_a = -1
    for name in SOURCE_ANALYSIS_HELPERS:
        j = cur.find(name)
        if j >= 0 and (i_a < 0 or j < i_a):
            i_a = j
    if i_a < 0:
        i_a = cur.find("源表分析")
    assert i_a >= 0, "选中详情缺少源表分析展示"
    assert i_a > i_q, "源表分析应在源表子目块之后"


def test_source_analysis_qty_is_labeled_hanliang_not_dinge():
    """分析子目数量是含量，不得标成定额工程量，也不得和源表子目工程量写混。"""
    blob = _analysis_helper_src()
    assert "含量" in blob
    assert "定额工程量" not in blob
    assert "工程量" not in blob
    assert re.search(r"\.qty", blob), "分析子目应展示存储的 qty（含量）"
    assert "source_quotas" not in blob


def test_source_analysis_merged_composition_labels():
    blob = _analysis_helper_src()
    for lab in ("人工费", "材料费", "机械费", "管理费和利润", "总价措施", "规费", "税金"):
        assert lab in blob, "分析构成缺少 %s" % lab
    assert "增值税" not in blob
    assert '"overhead"' not in blob and "'overhead'" not in blob
    assert '"profit"' not in blob and "'profit'" not in blob
    assert '"vat"' not in blob and "'vat'" not in blob
    assert "overhead_and_profit" in blob
    assert "unit_rates" in blob
    assert "amounts" in blob
    assert "materials" in blob
    assert "tax" in blob


def test_source_analysis_helper_does_not_call_pricing():
    blob = _analysis_helper_src()
    assert "v1Price(" not in blob
    assert "/price" not in blob
