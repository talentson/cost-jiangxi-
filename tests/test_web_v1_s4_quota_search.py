# -*- coding: utf-8 -*-
"""S4-03 编制台：右栏按编号或名称查询定额，勾选后进入待确认列表。"""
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


def test_right_pane_has_quota_search_before_price():
    for name in ("ensureV1Shell", "renderV1Workbench"):
        tmpl = _shell_template(name)
        assert 'id="v1-quota-q"' in tmpl, "%s 右栏模板缺少查询输入" % name
        assert "查询定额" in tmpl, "%s 右栏模板缺少查询按钮" % name
        i_q = tmpl.find('id="v1-quota-q"')
        i_labor = tmpl.find('id="v1-labor-box"')
        i_price = tmpl.find('id="v1-price-out"')
        assert i_labor >= 0 and i_price >= 0, "%s 模板缺组价区挂点" % name
        assert 0 <= i_q < i_labor, "%s 中查询框应在 #v1-labor-box 之前" % name
        assert i_q < i_price, "%s 中查询框应在 #v1-price-out 之前" % name
        i_cur = tmpl.find('id="v1-current"')
        assert i_cur >= 0
        after_cur = tmpl[i_cur:]
        close_cur = re.search(r'id="v1-current"[^>]*>.*?</div>', after_cur, re.S)
        assert close_cur, "%s 中 #v1-current 未闭合" % name
        assert close_cur.end() <= (i_q - i_cur), (
            "%s 中查询区不得放进 #v1-current 里面" % name
        )


def test_search_calls_quota_search_api_not_legacy_write():
    src = _func_src("searchV1Quota")
    assert "/api/quota/search" in src, "应复用 GET /api/quota/search"
    assert "limit=20" in src or "limit=" in src
    for banned in ("/api/edit/composition", "qeAttach(", "/api/edit/conv", "v1Price("):
        assert banned not in src, "查询不得调用 %s" % banned
    for name in ("ensureV1Shell", "renderV1Current", "showV1Suggest", "loadV1ModuleReco"):
        body = _func_src(name)
        for banned in ("/api/edit/composition", "qeAttach(", "/api/edit/conv"):
            assert banned not in body, "%s 不得调用 %s" % (name, banned)
        if name != "ensureV1Shell":
            assert "v1Price(" not in body, "%s 不得自动组价" % name


def test_search_empty_result_is_honest():
    src = _func_src("searchV1Quota")
    assert "没检索到" in src, "无结果时应如实说明定额库没检索到"
    assert "不编造" in src or "不会编造" in src


def test_search_requires_selected_bill_and_keyword():
    src = _func_src("searchV1Quota")
    assert "v1SelectedCode" in src and "v1Pid" in src, "未选中清单时不应查询"
    assert "先选" in src or "请先选择" in src
    assert "先填" in src or "请先填写" in src
    # 空关键字不得发请求：先判断关键字再出现接口路径
    i_empty = max(src.find("先填"), src.find("请先填写"))
    i_api = src.find("/api/quota/search")
    assert i_empty >= 0 and i_api >= 0 and i_empty < i_api, (
        "关键字为空时应先提示再查询，不得直接请求"
    )


def test_search_pick_joins_confirm_list_via_confirm():
    src = _func_src("searchV1Quota")
    blob = src
    html = _html()
    for name in ("ensureV1SuggestList", "bindV1SuggestConfirm", "appendV1SuggestCand"):
        if re.search(r"(?:async )?function %s\(" % name, html):
            blob += _func_src(name)
    blob += _func_src("showV1Suggest")
    assert "v1-cand" in src or "v1-cand" in blob, "点选应进入待确认列表 .v1-cand"
    assert "_cands" in src or "_cands" in blob
    assert re.search(r"no\s*:\s*\w+\.code", src), (
        "查询结果映射应为 {no: code, name, qty: \"1\"}"
    )
    assert re.search(r'qty\s*:\s*"1"', src), "查询点选数量应映射为 1"
    assert "series" in src and "book" in src, "结果应保留 series / book 依据"
    assert "/confirm" in blob, "确认仍须走 POST .../confirm"
    assert "class=\"act\"" in blob or "class='act'" in blob or 'class="act"' in blob
