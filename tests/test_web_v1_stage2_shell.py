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


def test_bianzhi_is_default_tab_and_old_tabs_are_demoted():
    markup = _markup()
    nav = re.search(r"<nav>(.*?)</nav>", markup, re.S)
    assert nav, "缺少导航"
    nav_html = nav.group(1)
    assert 'data-tab="v1"' in nav_html, "导航没有编制页签"
    assert re.search(r'<button[^>]*class="[^"]*\bon\b[^"]*"[^>]*data-tab="v1"', nav_html) or re.search(
        r'<button[^>]*data-tab="v1"[^>]*class="[^"]*\bon\b', nav_html
    ), "编制页签不是默认选中：%s" % nav_html
    assert not re.search(r'<button[^>]*class="[^"]*\bon\b[^"]*"[^>]*data-tab="proj"', nav_html), (
        "旧工程页签仍是默认选中"
    )
    assert "旧工程库" in nav_html or "预览" in nav_html, "旧工程页签未降级标注"
    assert 'id="pane-v1"' in markup and re.search(r'<section[^>]*id="pane-v1"[^>]*class="[^"]*\bpane\b[^"]*\bon\b', markup) or re.search(
        r'<section[^>]*class="[^"]*\bpane\b[^"]*\bon\b[^"]*"[^>]*id="pane-v1"', markup
    ), "默认可见的不是 #pane-v1"
    assert 'id="pane-proj"' in markup
    assert not re.search(r'<section[^>]*id="pane-proj"[^>]*class="[^"]*\bon\b', markup), (
        "#pane-proj 不应在冷启动时带 .on"
    )
    pane_v1 = re.search(r'<section[^>]*id="pane-v1".*?</section>', markup, re.S)
    assert pane_v1, "找不到 #pane-v1 区块"
    assert "P6.3" not in pane_v1.group(0), "编制主界面不得放置 P6.3 编辑"
    assert "挂定额" not in pane_v1.group(0), "编制主界面不得放置旧挂定额入口"


def test_import_is_primary_and_gbq_open_is_readonly_secondary():
    markup = _markup()
    # 两个按钮必须且只必须出现一次，避免迁入编制栏后 id 重复
    assert markup.count('id="btn-import"') == 1
    assert markup.count('id="btn-open-gbq"') == 1
    m_imp = re.search(r'<button([^>]*)id="btn-import"([^>]*)>([^<]*)</button>', markup)
    m_gbq = re.search(r'<button([^>]*)id="btn-open-gbq"([^>]*)>([^<]*)</button>', markup)
    assert m_imp and m_gbq
    imp_attrs = m_imp.group(1) + m_imp.group(2)
    gbq_attrs = m_gbq.group(1) + m_gbq.group(2)
    assert re.search(r'class="[^"]*\bact\b', imp_attrs), "导入清单必须是主按钮 act"
    assert not re.search(r'class="[^"]*\bact\b', gbq_attrs), "打开广联达件不得再与导入同为主色 act"
    assert re.search(r'class="[^"]*\bgh\b', gbq_attrs), "打开广联达件应为次级 gh 按钮"
    assert "只读预览" in m_gbq.group(3) or "只读预览" in gbq_attrs
    assert "加密" in gbq_attrs or "不是解密" in gbq_attrs or "不写工程库" in gbq_attrs or "不写工程库" in markup[markup.find("gbq-panel"):markup.find("gbq-panel")+800]
    pane = re.search(r'<section[^>]*id="pane-v1".*?</section>', markup, re.S)
    assert pane and 'id="btn-import"' in pane.group(0) and 'id="btn-open-gbq"' in pane.group(0), (
        "导入与只读预览按钮应放在编制页工具条，否则不点旧标签就无法导入"
    )
    assert 'id="v1-empty"' in markup and "表-08" in markup and "表-09" in pane.group(0)
    html = _html()
    assert "function showV1Pane(" in html, "缺少 showV1Pane()"


def test_workbench_renders_into_stable_pane_not_import_dialog():
    src = _func_src("renderV1Workbench")
    assert '$("#v1-workbench").innerHTML' in src or "$('#v1-workbench').innerHTML" in src, (
        "renderV1Workbench 必须把工作台写到 #v1-workbench"
    )
    assert '$("#imp-result").innerHTML' not in src, "工作台不得再画进导入对话框的 #imp-result"
    html = _html()
    # 导入成功后应关闭对话框并回到编制页
    assert 'showV1Pane()' in html
    assert re.search(r'\$\("#impdlg"\)\.classList\.remove\("on"\)', html)
    # #imp-go 成功路径里应调用 renderV1Workbench，且不要依赖对话框还开着
    assert "renderV1Workbench(r, bills)" in html
    markup = _markup()
    dlg = re.search(r'<div class="ovl" id="impdlg">(.*?)</div>\s*<!--', markup, re.S)
    # 对话框仍应有文件/体系/名称，不应再作为工作台容器来描述清单表
    assert 'id="imp-file"' in markup and 'id="imp-system"' in markup and 'id="imp-name"' in markup
    assert 'id="imp-go"' in markup and 'id="imp-close"' in markup
    # 关闭处理不得删掉 #v1-workbench
    assert re.search(r'\$\("#imp-close"\)\.onclick = \(\)=> \$\("#impdlg"\)\.classList\.remove\("on"\)', html)
    btn = _html()
    # 打开导入对话框时，已导入则不得清空 #v1-workbench
    assert "V1_IMPORTED" in btn
    assert 'v1-workbench' in _func_src("renderV1Workbench") or "$(\"#btn-import\")" in html


def test_reopening_import_dialog_does_not_clear_workbench_when_imported():
    html = _html()
    # btn-import 处理必须在 V1_IMPORTED 为真时跳过对 #v1-workbench 的清空
    assert "V1_IMPORTED" in html
    assert re.search(r'if\s*\(\s*!V1_IMPORTED\s*\)', html), "应保留未导入才清空的守卫"
    # 清空如果还在，只能针对对话框状态，不能写 #v1-workbench.innerHTML = ""
    m = re.search(r'\$\("#btn-import"\)\.onclick = \(\)=>\{(.*?)\n\};', html, re.S)
    assert m, "找不到 #btn-import 点击处理"
    body = m.group(1)
    assert '#v1-workbench").innerHTML = ""' not in body and "#v1-workbench').innerHTML = \"\"" not in body


def test_main_path_has_no_audit_or_reduction_entry():
    pane = re.search(r'<section[^>]*id="pane-v1".*?</section>', _markup(), re.S)
    assert pane, "缺少 #pane-v1"
    for banned in ("审核主通道", "审减", "送审", "审定"):
        assert banned not in pane.group(0), "编制主界面出现了审核路径文案：%s" % banned
    src = _func_src("renderV1Workbench")
    for banned in ("审核主通道", "审减", "送审", "审定"):
        assert banned not in src, "编制台渲染出现了审核路径文案：%s" % banned
    summary = _func_src("renderSummary")
    assert "审核主通道" not in summary, "旧汇总仍把直价计费称作审核主通道"
    markup = _markup()
    m_def = re.search(r'<button[^>]*data-tab="defects"[^>]*>([^<]*)</button>', markup)
    assert m_def, "旧口径事项页签应保留但须降级，而不是删除"
    assert "审减" not in m_def.group(1)
    assert "旧" in m_def.group(1) or "预览" in m_def.group(1) or "不是编制" in m_def.group(1)


def test_workbench_status_renders_warnings_and_source_priced_note():
    html = _html()
    assert "function renderV1Status(" in html, "缺少 renderV1Status"
    src = _func_src("renderV1Status")
    for field in ("warnings", "source_priced_note", "detect_note", "preflight"):
        assert field in src, "状态区没有展示字段 %s" % field
    assert "warnbox" in src, "有警告时必须用 warnbox，不能只画成功条"
    assert 'id="v1-status"' in src or 'id="v1-status"' in _func_src("renderV1Workbench")
    wb = _func_src("renderV1Workbench")
    assert "renderV1Status(" in wb, "renderV1Workbench 应调用 renderV1Status"
    assert "/price" not in src, "状态渲染不得发起组价"


def test_workbench_builds_tree_from_existing_unit_and_section_fields():
    html = _html()
    for name in ("v1GroupLabel", "v1BillsFiltered", "renderV1Tree", "renderV1BillsTable", "renderV1Current"):
        assert re.search(r"function %s\(" % name, html), "缺少 %s" % name
    assert 'V1_UNSECTIONED' in html and "未分部分类" in html
    assert "v1TreeFilter" in html and "v1SelectedCode" in html
    tree = _func_src("renderV1Tree")
    assert "unit_name" in tree and "section_name" in tree
    table = _func_src("renderV1BillsTable")
    for col in ("编码", "名称", "单位", "数量", "套法", "源表构成", "源表金额"):
        assert col in table, "清单表缺少列 %s" % col
    assert "不是本软件组价" in _func_src("renderV1Workbench") or "不是本软件组价" in _func_src("renderV1Status")
    cur = _func_src("renderV1Current")
    assert "推荐套法" in cur or "v1-suggest" in cur
    wb = _func_src("renderV1Workbench")
    assert "class=\"grid\"" in wb or "class='grid'" in wb or 'id="v1-grid"' in wb
    assert "renderV1Tree(" in wb and "renderV1BillsTable(" in wb


def test_bills_api_already_returns_unit_and_section_names(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    r = client.post("/api/v1/import", json={"path": SAMPLE_2013, "system_id": SYS13})
    assert r.status_code == 200, r.text
    pid = r.json()["project_id"]
    g = client.get("/api/v1/projects/%s/bills" % pid)
    assert g.status_code == 200, g.text
    bills = g.json()["bills"]
    assert bills, "导入后应有清单"
    for bill in bills:
        assert "unit_name" in bill and "section_name" in bill
        assert "source_amount" in bill
        assert "priced_amount" not in bill


def test_refresh_does_not_rebuild_labor_or_price_or_suggest_nodes():
    html = _html()
    assert "function ensureV1Shell(" in html
    refresh = _func_src("refreshV1Bills")
    assert "renderV1Workbench(" not in refresh, (
        "refreshV1Bills 不得再走整台 renderV1Workbench，否则会清掉确认态和结果区"
    )
    assert "renderV1Tree(" in refresh and "renderV1BillsTable(" in refresh
    assert 'innerHTML' not in refresh or (
        "#v1-price-out" not in refresh and "$(\"#v1-price-out\")" not in refresh
    )
    # 更严：刷新函数源码里不得出现清空结果区或人工区
    assert 'v1-price-out").innerHTML' not in refresh
    assert 'v1-labor-box").innerHTML' not in refresh
    assert 'v1-suggest").innerHTML' not in refresh
    wb = _func_src("renderV1Workbench")
    assert "ensureV1Shell(" in wb
    assert "emptyV1Labor(" in wb, "换工程时仍须作废人工确认"


def test_confirm_message_and_stale_price_hint_exist():
    html = _html()
    suggest = _func_src("showV1Suggest")
    assert "尚未组价" in suggest, "确认写入后应提示尚未组价"
    assert "refreshV1Bills(" in suggest
    # 确认提示必须在刷新之后仍写入，或写到刷新不会毁掉的节点
    assert suggest.rfind("尚未组价") > suggest.rfind("refreshV1Bills(") or "v1-confirm-msg" in suggest
    assert "v1-stale-note" in html
    assert "需重新出数" in html
    assert re.search(r"v1-stale-note", _func_src("v1PutQuotas") + _func_src("refreshV1Bills") + html)
    # 不得自动组价
    put = _func_src("v1PutQuotas")
    assert "v1Price(" not in put and "/price" not in put


def test_price_and_export_hooks_stay_on_main_pane_with_same_rules():
    markup = _markup()
    pane = re.search(r'<section[^>]*id="pane-v1".*?</section>', markup, re.S)
    # 稳定挂点应在编制页标记里预留，或由 ensureV1Shell / renderV1Workbench 创建
    html = _html()
    assert 'id="v1-price-out"' in html
    price = _func_src("renderV1Price")
    assert 'id="v1-export"' in price and 'id="v1-export-out"' in price
    assert "total_status" in price and "qty_basis" in price and "alt_calibers" in price
    assert "不相加" in price or "不相加" in _func_src("renderV1Export")
    exp = _func_src("v1Export")
    assert '"alt_calibers"' not in exp
    assert "v1PriceBody()" in exp
    assert re.search(r'encodeURIComponent\(v1Pid\)\s*\+\s*"/export"', exp)
    assert "不覆盖" in price or "不覆盖" in _func_src("renderV1Export") or "不覆盖历史" in html


ALLOWED_SYS = {"jx-2008-2004", "jx-2013-2004", "jx-2013-2017", "jx-2024-pending"}


def test_systems_endpoint_lists_registry_without_2006(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    r = client.get("/api/v1/systems")
    assert r.status_code == 200, r.text
    body = r.json()
    assert "systems" in body and isinstance(body["systems"], list) and body["systems"]
    ids = [row["system_id"] for row in body["systems"]]
    assert "jx-2013-2006" not in ids
    assert set(ids) <= ALLOWED_SYS or set(ids).isdisjoint({"jx-2013-2006"})
    for sid in ("jx-2008-2004", "jx-2013-2004", "jx-2013-2017"):
        assert sid in ids, "登记表缺少 %s：%s" % (sid, ids)
    by = {row["system_id"]: row for row in body["systems"]}
    if "jx-2024-pending" in by:
        st = str(by["jx-2024-pending"].get("status") or "")
        assert "待核实" in st or "pending" in st.lower() or "2024" in st


def test_import_dropdown_is_filled_from_registry_and_keeps_pending_wording():
    html = _html()
    assert "function fillImpSystems(" in html
    src = _func_src("fillImpSystems")
    assert "system_id" in src and "imp-system" in src
    assert "jx-2013-2006" not in src
    assert "待核实" in src
    assert "审定" not in src
    assert re.search(r"/api/v1/systems", html), "打开导入对话框时应请求 /api/v1/systems"
    assert "fillImpSystems(" in html
