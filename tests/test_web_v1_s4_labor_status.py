# -*- coding: utf-8 -*-
"""S4-06 编制台：组价前在市场人工框旁展示只读状态，文案与 v1LaborPayload() 一致。"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parent.parent
INDEX = BASE / "tools" / "web" / "static" / "index.html"
NODE = shutil.which("node")

EMPTY = {"tjRule": "", "tjMarket": "", "zsRule": "", "zsMarket": "", "confirmed": False}
FILLED_UNCONFIRMED = {"tjRule": "23.5", "tjMarket": "64",
                      "zsRule": "33.5", "zsMarket": "78", "confirmed": False}
PARTIAL_CONFIRMED = {"tjRule": "23.5", "tjMarket": "64",
                     "zsRule": "", "zsMarket": "", "confirmed": True}
INVALID_CONFIRMED = {"tjRule": "23.5", "tjMarket": "abc",
                     "zsRule": "33.5", "zsMarket": "78", "confirmed": True}
CONFIRMED_19 = {"tjRule": "23.5", "tjMarket": "64",
                "zsRule": "33.5", "zsMarket": "78", "confirmed": True}
CLEARED_AFTER_CONFIRM = dict(EMPTY, confirmed=True)

NO_SEND_STATES = (EMPTY, FILLED_UNCONFIRMED, PARTIAL_CONFIRMED,
                  INVALID_CONFIRMED, CLEARED_AFTER_CONFIRM)
NO_LABOR_TEXT = "本次只发体系，不带市场人工"
WITH_LABOR_TEXT = "本次将带 tj2005/zs2005"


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


def _nullary_src(name: str) -> str:
    html = _html()
    m = re.search(r"function %s\(\)\{(.*?)\n\}" % re.escape(name), html, re.S)
    assert m, "找不到 %s 函数" % name
    return "function %s(){%s\n}" % (name, m.group(1))


def _line(pattern: str, what: str) -> str:
    m = re.search(pattern, _html(), re.M)
    assert m, "找不到 %s 的源码（模式 %s）" % (what, pattern)
    return m.group(0)


def test_labor_box_has_readonly_status_beside_inputs():
    body = _func_src("renderV1Workbench")
    assert 'id="v1-labor-box"' in body
    assert 'id="v1-labor-status"' in body, "人工框旁应有组价前只读状态 #v1-labor-status"
    assert 'id="v1-labor-confirmed"' in body
    i_box = body.find('id="v1-labor-box"')
    i_confirm = body.find('id="v1-labor-confirmed"')
    i_status = body.find('id="v1-labor-status"')
    assert i_status > i_confirm > i_box, "只读状态应写在 #v1-labor-box 内、确认勾选旁"
    assert re.search(r"<(div|span)[^>]*id=\"v1-labor-status\"", body), (
        "#v1-labor-status 应为只读的 div/span，不得做成输入框"
    )
    assert "只读" in body, "人工框旁应标明这是只读状态"
    assert "renderV1LaborStatus" in body, "绘制工作台时应刷新只读状态"


def test_status_helpers_use_payload_and_fixed_copy():
    text_fn = _nullary_src("v1LaborStatusText")
    render_fn = _nullary_src("renderV1LaborStatus")
    assert "v1LaborPayload()" in text_fn, (
        "状态文案必须调用 v1LaborPayload()，不得另写一套发送判定"
    )
    assert NO_LABOR_TEXT in text_fn
    assert "本次将带" in text_fn
    assert "Object.keys" in text_fn, "带人工时的文案应来自 payload 的键，与发送体一致"
    assert "v1-labor-status" in render_fn
    assert "textContent" in render_fn
    assert "v1LaborStatusText" in render_fn
    assert "v1Price(" not in text_fn
    assert "v1Price(" not in render_fn
    assert "/price" not in text_fn
    assert "/price" not in render_fn
    for banned in ("23.5", "33.5", 'value="64"', 'value="78"'):
        assert banned not in text_fn, "状态函数不得预填样例单价：%s" % banned
        assert banned not in render_fn, "状态函数不得预填样例单价：%s" % banned


def test_status_updates_when_checkbox_or_fields_change():
    html = _html()
    m_in = re.search(
        r'document\.addEventListener\("input", ev => \{.*?\n\}\);',
        html,
        re.S,
    )
    assert m_in, "找不到人工单价 input 监听"
    src_in = m_in.group(0)
    assert "V1_LABOR_INPUTS" in src_in
    assert "renderV1LaborStatus()" in src_in, "四格变动后应刷新只读状态"

    m_ch = re.search(
        r'document\.addEventListener\("change", ev => \{.*?\n\}\);',
        html,
        re.S,
    )
    assert m_ch, "找不到确认勾选 change 监听"
    src_ch = m_ch.group(0)
    assert "v1-labor-confirmed" in src_ch
    assert "renderV1LaborStatus()" in src_ch, "勾选变动后应刷新只读状态"


@pytest.mark.skipif(NODE is None, reason="本机没有 node，无法执行页面脚本")
def test_status_text_agrees_with_v1LaborPayload(tmp_path):
    states = list(NO_SEND_STATES) + [CONFIRMED_19]
    script = "\n".join([
        _line(r"^let v1Labor = .*$", "v1Labor 状态"),
        _func_src("v1LaborPair"),
        _nullary_src("v1LaborPayload"),
        _nullary_src("v1LaborStatusText"),
        "const states = %s;" % json.dumps(states, ensure_ascii=False),
        "const out = states.map(s => { v1Labor = s; return {payload: v1LaborPayload(), text: v1LaborStatusText()}; });",
        "process.stdout.write(JSON.stringify(out));",
    ])
    js = tmp_path / "v1_labor_status.js"
    js.write_text(script, encoding="utf-8")
    proc = subprocess.run([NODE, str(js)], capture_output=True, text=True,
                          encoding="utf-8", timeout=60)
    assert proc.returncode == 0, "node 执行失败：%s" % proc.stderr
    rows = json.loads(proc.stdout)
    assert len(rows) == len(states)
    for state, row in zip(states, rows):
        payload, text = row.get("payload"), row.get("text")
        if state is CONFIRMED_19:
            assert payload == {"tj2005": [23.5, 64], "zs2005": [33.5, 78]}, (
                "确认且四格有效时 payload 不对：%r" % payload
            )
            assert text == WITH_LABOR_TEXT, (
                "将带 labor_price 时文案应与 payload 键一致，得到 %r" % text
            )
        else:
            assert payload is None, "不应发送时 payload 应为 null：state=%r payload=%r" % (state, payload)
            assert text == NO_LABOR_TEXT, (
                "不带 labor_price 时文案应为 %r，state=%r 得到 %r" % (NO_LABOR_TEXT, state, text)
            )


def test_price_result_still_uses_v1_labor_sent():
    src = _func_src("renderV1Price")
    assert src.count('id="v1-labor-sent"') >= 2, "组价后仍须用 #v1-labor-sent 回显是否带人工"
    assert "request_labor_price" in src
    assert 'id="v1-labor-status"' not in src, "组价结果回显不得改用组价前状态节点"


def test_no_prefilled_sample_labor_prices_in_workbench():
    body = _func_src("renderV1Workbench")
    for banned in ('value="64"', 'value="78"', 'value="23.5"', 'value="33.5"'):
        assert banned not in body, "工作台把样例人工单价预填成默认值：%s" % banned
