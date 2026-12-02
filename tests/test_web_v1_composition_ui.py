# -*- coding: utf-8 -*-
"""阶段 3.2：编制台页面展示源表构成。读取 index.html 函数原文，不新开浏览器。"""
from __future__ import annotations

import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
INDEX = BASE / "tools" / "web" / "static" / "index.html"


def _html() -> str:
    assert INDEX.is_file(), "前端静态页缺失：%s" % INDEX
    return INDEX.read_text(encoding="utf-8")


def _func_src(name: str) -> str:
    html = _html()
    m = re.search(r"(?:async )?function %s\(([^)]*)\)\{(.*?)\n\}" % re.escape(name),
                  html, re.S)
    assert m, "找不到 %s 函数" % name
    return "function %s(%s){%s\n}" % (name, m.group(1), m.group(2))


def _detail_src() -> str:
    """详情展示可能在 renderV1Current 或独立 helper 里。"""
    html = _html()
    blob = _func_src("renderV1Current")
    for name in ("v1SourceCompositionDetail", "v1CompHtml", "renderV1SourceComposition"):
        if re.search(r"function %s\(" % name, html):
            blob += "\n" + _func_src(name)
    return blob


def test_bills_table_has_source_composition_column():
    table = _func_src("renderV1BillsTable")
    for col in ("编码", "名称", "单位", "数量", "套法", "源表构成", "源表金额"):
        assert col in table, "清单表缺少列 %s" % col
    assert "已导入" in table
    assert "无" in table
    for lab in ("人工费", "材料费", "机械费", "管理费", "利润", "总价措施", "规费", "增值税"):
        assert lab not in table, "清单表不应展开八项：%s" % lab


def test_current_panel_shows_eight_items_and_source_label():
    cur = _func_src("renderV1Current")
    blob = _detail_src()
    for lab in ("源表综合单价", "源表合价", "人工费", "材料费", "机械费", "管理费", "利润", "总价措施", "规费", "增值税", "构成合计"):
        assert lab in blob, "详情缺少 %s" % lab
    assert "源表构成，不是本软件取费结果" in blob
    assert "无源表构成" in blob
    assert "分位差" in blob
    assert "v1Price(" not in blob
    assert "/price" not in blob
    assert "推荐套法" in cur or "v1-suggest" in cur
    assert "source_composition" in blob
    assert "source_price" in blob
    assert "source_amount" in blob


def test_current_panel_still_loads_module_recommend():
    cur = _func_src("renderV1Current")
    assert "loadV1ModuleReco(" in cur
