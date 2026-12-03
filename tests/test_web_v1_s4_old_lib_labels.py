# -*- coding: utf-8 -*-
"""S4-07：旧工程库空态与旧编辑入口标注；旧骨架不得写入 v1 套法或绕过确认组价。"""
from __future__ import annotations

import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
INDEX = BASE / "tools" / "web" / "static" / "index.html"

WORKBENCH_HINT = "要编制请到编制页导入表-08/表-09"
OLD_EDIT_LABEL = "旧工程库编辑，不是 v1 编制台"
V1_WRITE_MARKERS = (
    "/api/v1/",
    "/confirm",
    "v1Price(",
    "v1Confirm(",
    "/price",
)


def _html() -> str:
    assert INDEX.is_file(), "前端静态页缺失：%s" % INDEX
    return INDEX.read_text(encoding="utf-8")


def _markup() -> str:
    return _html().split("<script>", 1)[0]


def _func_src(name: str) -> str:
    html = _html()
    m = re.search(
        r"(?:async )?function %s\(([^)]*)\)\{(.*?)\n\}" % re.escape(name),
        html,
        re.S,
    )
    assert m, "找不到 %s 函数" % name
    return "function %s(%s){%s\n}" % (name, m.group(1), m.group(2))


def _pane(pane_id: str) -> str:
    markup = _markup()
    m = re.search(r'<section[^>]*id="%s".*?</section>' % re.escape(pane_id), markup, re.S)
    assert m, "找不到 #%s 区块" % pane_id
    return m.group(0)


def test_old_library_empty_state_points_to_workbench_import():
    src = _func_src("renderItems")
    assert "这个工程还没有清单" in src, "旧工程库空态文案丢失"
    assert WORKBENCH_HINT in src, "旧工程库空态应指向编制页导入表-08/表-09"
    assert "import-csv" in src and "import-boq-xlsx" in src, "不得删掉既有 CLI 导入说明"


def test_old_library_no_project_banner_points_to_workbench_import():
    src = _func_src("loadProjects")
    assert "没有工程" in src, "旧工程库无工程提示丢失"
    assert WORKBENCH_HINT in src, "无工程时的 CLI 空态也应指向编制页导入"


def test_attach_quota_button_labeled_old_library_not_v1():
    src = _func_src("renderItems")
    assert "挂定额" in src and "item-quota" in src, "不得拆除「挂定额…」入口"
    assert OLD_EDIT_LABEL in src, "「挂定额…」应标注旧工程库编辑，不是 v1 编制台"


def test_quota_entry_panel_labeled_old_library_not_v1():
    src = _func_src("qeRefresh")
    assert "② 挂定额" in src, "不得拆除挂定额编辑面板"
    assert OLD_EDIT_LABEL in src, "挂定额面板应标注旧工程库编辑，不是 v1 编制台"


def test_p63_card_labeled_old_library_not_v1():
    pane = _pane("pane-proj")
    assert "P6.3" in pane, "不得拆除 P6.3 卡片"
    assert OLD_EDIT_LABEL in pane, "P6.3 应标注旧工程库编辑，不是 v1 编制台"
    pane_v1 = _pane("pane-v1")
    assert "P6.3" not in pane_v1, "编制主界面不得放置 P6.3 编辑"
    assert "挂定额" not in pane_v1, "编制主界面不得放置旧挂定额入口"


def test_old_editors_not_wired_into_v1_price_or_confirm():
    qe_attach = _func_src("qeAttach")
    qe_search = _func_src("qeSearch")
    qe_refresh = _func_src("qeRefresh")
    edit_post = _func_src("editPost")
    for name, src in (
        ("qeAttach", qe_attach),
        ("qeSearch", qe_search),
        ("qeRefresh", qe_refresh),
        ("editPost", edit_post),
    ):
        for banned in V1_WRITE_MARKERS:
            assert banned not in src, "%s 不得接入 v1 组价/确认路径：发现 %s" % (name, banned)
    assert "/api/edit/composition" in qe_attach, "挂定额写入仍应走旧 /api/edit/composition"
    html = _html()
    m_comp = re.search(
        r'\$\("#btn-e-comp"\)\.onclick = \(\)=>\{.*?\n\};',
        html,
        re.S,
    )
    assert m_comp, "找不到 P6.3 保存组价处理"
    assert "/api/edit/composition" in m_comp.group(0)
    for banned in V1_WRITE_MARKERS:
        assert banned not in m_comp.group(0), "P6.3 保存组价不得接入 v1：发现 %s" % banned
    m_conv = re.search(
        r'\$\("#btn-e-conv"\)\.onclick = \(\)=>\{.*?\n\};',
        html,
        re.S,
    )
    assert m_conv, "找不到 P6.3 应用换算处理"
    assert "/api/edit/conv" in m_conv.group(0)
    for banned in V1_WRITE_MARKERS:
        assert banned not in m_conv.group(0), "P6.3 应用换算不得接入 v1：发现 %s" % banned


def test_diagnostic_pack_not_removed():
    markup = _markup()
    assert 'id="btn-diag"' in markup, "不得拆除诊断包按钮"
    assert "诊断包" in markup
    html = _html()
    assert "exportDiag(" in html, "不得拆除诊断包导出逻辑"