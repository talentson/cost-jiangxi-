# -*- coding: utf-8 -*-
"""S4-01 / S4-02 编制台：推荐与确认进入右栏，模块候选不得直接写入。"""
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


def _shell_template(name: str) -> str:
    src = _func_src(name)
    tmpl = None
    for m in re.finditer(r"`([^`]*?)`", src, re.S):
        body = m.group(1)
        if 'id="v1-suggest"' in body and 'id="v1-current"' in body:
            tmpl = body
            break
    assert tmpl, "%s 的模板里缺少 #v1-current 与 #v1-suggest" % name
    return tmpl


def test_suggest_pane_is_in_right_card_after_current_before_price():
    for name in ("ensureV1Shell", "renderV1Workbench"):
        tmpl = _shell_template(name)
        i_cur = tmpl.find('id="v1-current"')
        i_sug = tmpl.find('id="v1-suggest"')
        i_labor = tmpl.find('id="v1-labor-box"')
        i_price = tmpl.find('id="v1-price-out"')
        assert i_cur >= 0 and i_sug >= 0, "%s 模板缺挂点" % name
        assert i_labor >= 0 and i_price >= 0, "%s 模板缺组价区挂点" % name
        assert i_cur < i_sug, "%s 中 #v1-suggest 应在 #v1-current 之后" % name
        assert i_sug < i_labor, "%s 中 #v1-suggest 应在 #v1-labor-box 之前" % name
        assert i_sug < i_price, "%s 中 #v1-suggest 应在 #v1-price-out 之前" % name
        after_cur = tmpl[i_cur:]
        close_cur = re.search(r'id="v1-current"[^>]*>.*?</div>', after_cur, re.S)
        assert close_cur, "%s 中 #v1-current 未闭合" % name
        assert close_cur.end() <= (i_sug - i_cur), (
            "%s 中 #v1-suggest 不得放进 #v1-current 里面" % name
        )


def test_v1_confirm_button_has_act_class():
    html = _html()
    m = re.search(r"<button\b[^>]*\bid=\"v1-confirm\"[^>]*>", html)
    if not m:
        m = re.search(r"<button\b[^>]*\bid='v1-confirm'[^>]*>", html)
    assert m, "找不到 #v1-confirm 按钮"
    tag = m.group(0)
    assert re.search(r'class="[^"]*\bact\b', tag) or re.search(r"class='[^']*\bact\b", tag), (
        "确认按钮应带 class=\"act\"：%s" % tag
    )


def test_module_reco_does_not_attach_or_claim_direct_write():
    src = _func_src("loadV1ModuleReco")
    assert "/attach" not in src, "编制台模块推荐不得再 POST /mod/.../attach"
    assert "直接写入本工程" not in src, "不得再提示据此采用会直接写入本工程"
    assert "采用失败" not in src and ">采用<" not in src and "已采用" not in src


def test_module_reco_joins_same_confirm_list():
    src = _func_src("loadV1ModuleReco")
    assert "v1-suggest" in src or "v1-cand" in src, (
        "模块候选应进入与推荐相同的待确认列表"
    )
    assert re.search(r"no\s*:\s*\w+\.quota", src) or re.search(r"no:\s*\w+\.quota", src), (
        "模块确认映射应为 {no: quota, name, qty: \"1\"}"
    )
    assert re.search(r'qty\s*:\s*"1"', src), "模块候选确认数量应映射为 1"


def test_confirm_path_stays_on_confirm_and_does_not_price():
    sug = _func_src("showV1Suggest")
    assert "/confirm" in sug, "确认路径仍须在 showV1Suggest 里调用 /confirm"
    assert "v1Price(" not in sug
    mod = _func_src("loadV1ModuleReco")
    assert "v1Price(" not in mod
    assert "/attach" not in mod


def test_confirm_reads_live_candidate_list():
    src = _func_src("showV1Suggest")
    assert re.search(r"\._cands", src), "确认时应读取待确认列表"
    # 赋值之外还须读取，才能纳入随后追加的模块候选
    assert len(re.findall(r"_cands", src)) >= 2, "确认勾选不得只闭包初次候选"


def test_missing_quota_selection_opens_suggest():
    src = _func_src("renderV1Current")
    assert "showV1Suggest(" in src, "选中缺套法清单应自动打开推荐"
    assert re.search(
        r'quota_status\s*===\s*["\']缺套法["\'][\s\S]{0,300}showV1Suggest\(',
        src,
    ), "只有缺套法才自动打开推荐，以免冲掉已确认提示"


def test_ensure_relocates_legacy_suggest_into_right_card():
    src = _func_src("ensureV1Shell")
    assert "insertBefore(" in src, (
        "旧会话若 #v1-suggest 仍在组价区下方，ensureV1Shell 应把它迁到右栏"
    )
    assert re.search(r"v1-current", src) and re.search(r"v1-suggest", src)
    assert "parentNode" in src, "迁移时应保留原节点（及其 innerHTML）"
