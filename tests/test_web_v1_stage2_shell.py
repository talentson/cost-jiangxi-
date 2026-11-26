# -*- coding: utf-8 -*-
"""阶段 2 编制台界面合同：主路径壳子、措辞、对话框迁出、分部树、确认态与体系下拉。

测试风格与 tests/test_web_v1_labor_price_entry.py、test_web_v1_export_entry.py 相同：
读取 tools/web/static/index.html 做源码断言；需要接口时用 TestClient。
不新开浏览器栈。
"""
from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from tools.web.app import app

BASE = Path(__file__).resolve().parent.parent
INDEX = BASE / "tools" / "web" / "static" / "index.html"

SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"
SYS13 = "jx-2013-2004"


def _html() -> str:
    assert INDEX.is_file(), "前端静态页缺失：%s" % INDEX
    return INDEX.read_text(encoding="utf-8")


def _markup() -> str:
    """脚本之前的标记（标题、页头、导航、引导、对话框）。"""
    html = _html()
    return html.split("<script>", 1)[0]


def _func_src(name: str) -> str:
    html = _html()
    m = re.search(r"(?:async )?function %s\(([^)]*)\)\{(.*?)\n\}" % re.escape(name),
                  html, re.S)
    assert m, "找不到 %s 函数" % name
    return "function %s(%s){%s\n}" % (name, m.group(1), m.group(2))


def _client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(tmp_path / "v1_projects"))
    return TestClient(app)


def test_title_and_heading_are_workbench_not_readonly_mini_ui():
    markup = _markup()
    m_title = re.search(r"<title>([^<]*)</title>", markup)
    m_h1 = re.search(r"<h1>([^<]*)</h1>", markup)
    assert m_title and m_h1, "缺少 title 或 h1"
    assert m_title.group(1) == "江西计价 · 编制工作台", m_title.group(1)
    assert m_h1.group(1) == "江西计价 · 编制工作台", m_h1.group(1)
    assert "最小界面" not in m_title.group(1) and "只读" not in m_title.group(1)
    assert "最小界面" not in m_h1.group(1)


def test_header_regime_and_welcome_do_not_label_2013_2017_available():
    markup = _markup()
    m_badge = re.search(r'<span class="([^"]*)" id="b-2013">([^<]*)</span>', markup)
    assert m_badge, "找不到 #b-2013"
    assert "ok" not in m_badge.group(1).split(), "2013 徽标不得再用 badge ok：%s" % m_badge.group(1)
    assert "待核实" in m_badge.group(2), m_badge.group(2)
    assert "可用" not in m_badge.group(2) and "审定" not in m_badge.group(2)

    m_reg = re.search(r'<option value="2013">([^<]*)</option>', markup)
    assert m_reg, "找不到口径下拉 2013 选项"
    assert "待核实" in m_reg.group(1) and "可用" not in m_reg.group(1), m_reg.group(1)

    m_boq = re.search(r'<option value="2013">([^<]*)</option>', markup[markup.find("w-boq"):])
    assert m_boq, "找不到引导新建 2013 选项"
    assert "待核实" in m_boq.group(1) and "可用" not in m_boq.group(1), m_boq.group(1)


def test_welcome_first_step_is_import_to_workbench():
    markup = _markup()
    assert 'id="w-import"' in markup, "引导缺少导入编制台第一步"
    m = re.search(r'<div class="step" id="w-import">(.*?)</div>', markup, re.S)
    assert m and "表-08" in m.group(1) and "表-09" in m.group(1), m.group(0) if m else "无"
    html = _html()
    assert re.search(r'\$\("#w-import"\)\.onclick', html), "引导导入步没有点击处理"
    assert '$("#btn-import").click()' in html, "导入步应打开已有导入入口，不另写上传实现"


def test_old_preview_copy_does_not_call_2013_fee_available():
    load = _func_src("loadProject")
    assert "可出件（2013 清单 / 江西2017 费用定额）" not in load
    assert "待核实" in load, "旧工程预览在 2013 通道上应提示待核实，而不是可出件"
    summary = _func_src("renderSummary")
    assert "口径可用" not in summary
