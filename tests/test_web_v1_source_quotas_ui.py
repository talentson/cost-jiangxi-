# -*- coding: utf-8 -*-
"""阶段 4.3：编制台页面展示源表子目。读取 index.html 函数原文，不新开浏览器。"""
from __future__ import annotations

import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
INDEX = BASE / "tools" / "web" / "static" / "index.html"

SOURCE_QUOTA_HELPERS = (
    "v1SourceQuotasDetail",
    "v1SourceQuotaDetail",
    "renderV1SourceQuotas",
)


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


def _quotas_detail_src() -> str:
    """源表子目展示可能在 renderV1Current 或独立 helper 里。"""
    html = _html()
    blob = _func_src("renderV1Current")
    for name in SOURCE_QUOTA_HELPERS:
        if re.search(r"function %s\(" % name, html):
            blob += "\n" + _func_src(name)
    return blob


def test_bills_table_has_source_quotas_column():
    table = _func_src("renderV1BillsTable")
    for col in ("编码", "名称", "单位", "数量", "套法", "源表构成", "源表子目", "源表金额"):
        assert col in table, "清单表缺少列 %s" % col
    assert "已导入" in table
    assert "无" in table
    for lab in ("人工费", "材料费", "机械费", "管理费", "利润", "总价措施", "规费", "增值税"):
        assert lab not in table, "清单表不应展开八项：%s" % lab
    assert "<th>工程量</th>" not in table
    assert "<th>源表综合单价</th>" not in table
    assert "<th>源表综合合价</th>" not in table


def test_bills_table_does_not_dump_source_quotas_array():
    table = _func_src("renderV1BillsTable")
    # 列表只用条数或有无摘要，不得把子目行铺进清单表。
    assert "source_quota_count" in table or "source_quotas" in table
    if "source_quotas" in table:
        assert ".map(" not in table.split("source_quotas", 1)[1][:200], (
            "清单表不应展开 source_quotas 数组"
        )


def test_current_panel_shows_source_quotas_and_source_label():
    cur = _func_src("renderV1Current")
    blob = _quotas_detail_src()
    for lab in ("编号", "名称", "单位", "工程量", "源表综合单价", "源表综合合价"):
        assert lab in blob, "详情缺少 %s" % lab
    for lab in ("人工费", "材料费", "机械费", "管理费", "利润", "总价措施", "规费", "增值税"):
        assert lab in blob, "子目构成缺少 %s" % lab
    assert "源表子目，不是本软件套法或组价结果" in blob
    assert "无源表子目" in blob
    assert "分位差" in blob
    assert "v1Price(" not in blob
    assert "/price" not in blob
    assert "source_quotas" in blob
    assert "source_amount" in blob
    assert "推荐套法" in cur or "v1-suggest" in cur
    assert "bill.quotas =" not in blob
    assert "quotas.push" not in blob


def test_source_quotas_detail_comes_after_composition_block():
    cur = _func_src("renderV1Current")
    i_comp = cur.find("v1SourceCompositionDetail")
    assert i_comp >= 0, "选中详情应先展示源表构成块"
    i_q = -1
    for name in SOURCE_QUOTA_HELPERS:
        j = cur.find(name)
        if j >= 0 and (i_q < 0 or j < i_q):
            i_q = j
    if i_q < 0:
        i_q = cur.find("源表子目")
    assert i_q >= 0, "选中详情缺少源表子目展示"
    assert i_q > i_comp, "源表子目应在源表构成块之后"


def test_source_quotas_gap_uses_amount_sum_not_pricing():
    """子目合价之和与源表合价不等时显示分位差；不改数字、不调用组价。

    锁定对账例：010101001005 清单合价 811.59，子目 1-134 合价 812.72，差 1.13。
    """
    blob = _quotas_detail_src()
    # 分位差计算应落在子目 helper / 详情里，并对照源表合价（source_amount），
    # 而不是把差额抹平或送去组价。
    assert "分位差" in blob
    assert "source_amount" in blob
    assert re.search(r"\.amount", blob), "分位差应对子目 amount 求和"
    assert "v1Price(" not in blob
    assert "/price" not in blob
    assert "数字未改" in blob or "不改数字" in blob
    # 抽查数字本身不应被写死改写；展示逻辑用字段计算。
    assert "811.59" not in blob
    assert "812.72" not in blob


def test_current_panel_still_loads_module_recommend():
    cur = _func_src("renderV1Current")
    assert "loadV1ModuleReco(" in cur
