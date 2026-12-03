# -*- coding: utf-8 -*-
"""S4-08：主导航次级页签收纳为分组或折叠；编制仍为默认落地页，既有页签能力不删。"""
from __future__ import annotations

import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
INDEX = BASE / "tools" / "web" / "static" / "index.html"

OLD_LIB_GROUP = "旧工程库 / 预览"
REF_GROUP = "参考资料 / 模块"

# 编制留在主导航顶层；其余 17 个按阶段 2 之后的类别收纳。
OLD_LIB_TABS = {
    "proj": "旧工程库 / 预览",
    "quota": "定额换算（点选）",
    "mat": "材料价",
    "rep": "报表产物",
    "health": "健康",
    "unit24": "2024 单位（待核实）",
    "defects": "旧工程口径事项（预览，不是编制主路径）",
    "iprice": "信息价库（只读）",
}
MODULE_TABS = {
    "modts": "台班参考价",
    "modregs": "规范条文",
    "modinfo": "材料信息价",
    "modindlib": "造价指标库",
    "modquota": "定额库推荐",
    "modmeasure": "措施项目",
    "modres": "人材机汇总",
    "modind": "造价指标",
    "modq": "数据质量",
}
ALL_TABS = {"v1": "编制", **OLD_LIB_TABS, **MODULE_TABS}


def _html() -> str:
    assert INDEX.is_file(), "前端静态页缺失：%s" % INDEX
    return INDEX.read_text(encoding="utf-8")


def _markup() -> str:
    return _html().split("<script>", 1)[0]


def _nav() -> str:
    m = re.search(r"<nav>(.*?)</nav>", _markup(), re.S)
    assert m, "缺少导航"
    return m.group(1)


def _group_body(label: str) -> str:
    nav = _nav()
    m = re.search(
        r"<details[^>]*>\s*<summary[^>]*>\s*%s\s*</summary>(.*?)</details>"
        % re.escape(label),
        nav,
        re.S,
    )
    assert m, "找不到以「%s」为标签的分组或折叠（details/summary）" % label
    return m.group(1)


def _tab_button(html: str, tab: str) -> re.Match[str]:
    m = re.search(
        r'<button([^>]*)data-tab="%s"([^>]*)>([^<]*)</button>' % re.escape(tab),
        html,
    )
    assert m, "找不到 data-tab=%s 的页签按钮" % tab
    return m


def test_nav_groups_exist_and_bianzhi_stays_top_level():
    nav = _nav()
    assert OLD_LIB_GROUP in nav
    assert REF_GROUP in nav
    old_body = _group_body(OLD_LIB_GROUP)
    ref_body = _group_body(REF_GROUP)
    v1 = _tab_button(nav, "v1")
    assert v1.group(3).strip() == "编制"
    v1_attrs = v1.group(1) + v1.group(2)
    assert re.search(r'class="[^"]*\bon\b', v1_attrs), "编制页签不是默认选中"
    assert 'data-tab="v1"' not in old_body
    assert 'data-tab="v1"' not in ref_body
    before = nav.split("<details", 1)[0]
    assert 'data-tab="v1"' in before, "编制应留在主导航顶层，不进折叠组"
    assert 'data-tab="proj"' not in before
    # 冷启动折叠，降低 18 个并列页签的扫描成本
    for label, body in ((OLD_LIB_GROUP, old_body), (REF_GROUP, ref_body)):
        opener = re.search(
            r"<details([^>]*)>\s*<summary[^>]*>\s*%s\s*</summary>"
            % re.escape(label),
            nav,
            re.S,
        )
        assert opener, "缺少「%s」的 details" % label
        assert not re.search(r"\bopen\b", opener.group(1) or ""), (
            "「%s」分组冷启动不应展开" % label
        )


def test_old_library_preview_tabs_are_inside_old_lib_group():
    old_body = _group_body(OLD_LIB_GROUP)
    ref_body = _group_body(REF_GROUP)
    for tab, title in OLD_LIB_TABS.items():
        btn = _tab_button(old_body, tab)
        assert btn.group(3).strip() == title, "%s 文案被改掉：%s" % (tab, btn.group(3))
        assert ('data-tab="%s"' % tab) not in ref_body
        assert not re.search(r'class="[^"]*\bon\b', btn.group(1) + btn.group(2)), (
            "次级页签 %s 不得成为默认选中" % tab
        )


def test_module_tabs_are_inside_reference_group():
    old_body = _group_body(OLD_LIB_GROUP)
    ref_body = _group_body(REF_GROUP)
    for tab, title in MODULE_TABS.items():
        btn = _tab_button(ref_body, tab)
        assert btn.group(3).strip() == title, "%s 文案被改掉：%s" % (tab, btn.group(3))
        assert ('data-tab="%s"' % tab) not in old_body
        assert not re.search(r'class="[^"]*\bon\b', btn.group(1) + btn.group(2)), (
            "次级页签 %s 不得成为默认选中" % tab
        )


def test_all_previous_tabs_and_panes_still_openable():
    nav = _nav()
    markup = _markup()
    html = _html()
    assert len(ALL_TABS) == 18
    for tab, title in ALL_TABS.items():
        btn = _tab_button(nav, tab)
        assert btn.group(3).strip() == title
        pane = re.search(
            r'<section[^>]*id="pane-%s"' % re.escape(tab),
            markup,
        )
        assert pane, "缺少 #pane-%s，页签将无法打开" % tab
    # 切页仍绑定 nav 内全部 button（含分组内的），按 data-tab 打开对应 pane
    click = re.search(
        r'document\.querySelectorAll\("nav button"\)\.forEach\(b=>b\.onclick=\(\)=>\{(.*?)\n\}\);',
        html,
        re.S,
    )
    assert click, "找不到主导航按钮切页处理"
    body = click.group(1)
    assert 'querySelectorAll("nav button")' in body or "classList.remove" in body
    assert '$("#pane-"+b.dataset.tab)' in body or '$("#pane-" + b.dataset.tab)' in body
    assert "closest" in body and "details" in body and ".open" in body, (
        "点次级页签时应展开所在分组，否则页签仍被收起"
    )
    show = re.search(r"function showV1Pane\(\)\{(.*?)\}", html, re.S)
    assert show and 'nav button[data-tab="v1"]' in show.group(1)
    assert re.search(
        r"""document\.querySelector\(`nav button\[data-tab="\$\{t\}"\]`\)""",
        html,
    ) or 'nav button[data-tab="${t}"]' in html, "按 ?tab= 打开页签的路径不得断开"


def test_default_landing_is_bianzhi_not_audit():
    markup = _markup()
    nav = _nav()
    assert re.search(
        r'<button[^>]*class="[^"]*\bon\b[^"]*"[^>]*data-tab="v1"', nav
    ) or re.search(
        r'<button[^>]*data-tab="v1"[^>]*class="[^"]*\bon\b', nav
    ), "冷启动默认页签不是编制"
    assert re.search(
        r'<section[^>]*id="pane-v1"[^>]*class="[^"]*\bpane\b[^"]*\bon\b', markup
    ) or re.search(
        r'<section[^>]*class="[^"]*\bpane\b[^"]*\bon\b[^"]*"[^>]*id="pane-v1"',
        markup,
    ), "冷启动默认可见的不是 #pane-v1"
    on_tabs = re.findall(r'<button([^>]*class="[^"]*\bon\b[^"]*"[^>]*)>', nav)
    for attrs in on_tabs:
        assert 'data-tab="v1"' in attrs, "默认选中的不是编制：%s" % attrs
        assert "审减" not in attrs
    assert not re.search(r'data-tab="[^"]*audit', nav, re.I)
    assert "审减" not in nav
    # 不得把官方导航标签搬进本软件主导航
    for banned in ("广联达", "神机妙算", "GCCP", "云计价", "新建预算"):
        assert banned not in nav, "主导航出现了官方导航文案：%s" % banned


def test_main_path_buttons_stay_on_bianzhi_pane():
    pane = re.search(r'<section[^>]*id="pane-v1".*?</section>', _markup(), re.S)
    assert pane, "缺少 #pane-v1"
    assert 'id="btn-import"' in pane.group(0), "导入清单必须留在编制页"
    assert "导入清单" in pane.group(0)
    html = _html()
    # 组价 / 导出 / 确认套定额由编制台 JS 画进工作台，不得迁到其它页签
    assert "组价出数" in html and 'class="act v1-price"' in html
    assert 'id="v1-export"' in html and "导出" in html
    assert 'id="v1-confirm"' in html and "确认写入勾选套法" in html
    assert "function renderV1Workbench(" in html
    assert "function renderV1Price(" in html or "renderV1Price(" in html
