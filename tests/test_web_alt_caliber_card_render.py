# -*- coding: utf-8 -*-
"""T-20261123-007：组价结果卡按 /price 原文列出「标签 / A / 人工 / 总价」。

根因（T-20261123-006 取证）：结果卡的对照口径把接口返回的带千分位字符串金额
（如 `"5,246.48"`）直接喂给 `Number()`，`Number("5,246.48")` 是 NaN；并且
`one()` 只取 `x.total / x.amount / x.value`，从未读取 `x.A / x.labor`，
于是每行只剩一个（且常常是）NaN 的总价。

本测试不另写一份「等价逻辑」，而是用 Node 执行 index.html 里**真实的**
`renderV1Price`，喂 006 落盘的真实响应形态（A/labor/total 都是带逗号的字符串），
再读渲染出的结果卡文本。没有 node 时跳过（不伪装通过）。
"""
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

pytestmark = pytest.mark.skipif(NODE is None, reason="本机没有 node，无法执行页面渲染脚本")

# 006 取证落盘的真实 /price 响应（out/qa/T-20261123-006_ui_evidence/price_alt_raw.json）
PRICE = {
    "system_id": "jx-2013-2004",
    "profession": "金属结构制作安装工程",
    "profession_source": "注释 Trade",
    "status": "待核实",
    "total": "26354.39",
    "total_status": "出数（定额价口径）",
    "qty_basis": "按清单量折算口径",
    "alt_calibers": [
        {"label": "单条/按件口径·B1-204·库内基价",
         "A": "13,132.02", "labor": "1,631.45", "total": "17,366.23"},
        {"label": "单条/按件口径·A6-29·库内基价",
         "A": "5,246.48", "labor": "744.48", "total": "6,938.11"},
        {"label": "单条/按件口径·A6-45·库内基价",
         "A": "327.45", "labor": "26.32", "total": "433.05"},
        {"label": "单条/按件口径·A6-51·库内基价",
         "A": "567.88", "labor": "44.18", "total": "750.98"},
        {"label": "单条/按件口径·A6-18·库内基价",
         "A": "4,430.19", "labor": "248.16", "total": "5,858.65"},
        {"label": "单条/按件口径·A4-476·库内基价",
         "A": "5,696.55", "labor": "575.75", "total": "7,533.32"},
    ],
    "identity_check": "0.00",
    "identity_ok": True,
    "note": "本表为定额价口径，未含材料/机械市场价差，不可与真实报价直接比较",
    "bills": [],
    "unpriced": [],
}


def _html() -> str:
    assert INDEX.is_file(), "前端静态页缺失：%s" % INDEX
    return INDEX.read_text(encoding="utf-8")


def _one(pattern: str, what: str) -> str:
    m = re.search(pattern, _html(), re.M)
    assert m, "找不到 %s 的源码（模式 %s）" % (what, pattern)
    return m.group(0)


def _func_src(name: str) -> str:
    html = _html()
    m = re.search(r"function %s\([^)]*\)\{(.*?)\n\}" % re.escape(name), html, re.S)
    assert m, "找不到 %s 函数体" % name
    return "function %s(r){" % name + m.group(1) + "\n}"


def _render(payload: dict, tmp_path: Path) -> str:
    """在 Node 里跑真实 renderV1Price，返回结果卡 #v1-price-out 的 innerHTML。"""
    script = "\n".join([
        _one(r"^const fmt = .*$", "fmt"),
        _one(r"^const esc = .*$", "esc"),
        "const __nodes = {};",
        "const document = {querySelector: s => (__nodes[s] || (__nodes[s] = {innerHTML: ''}))};",
        "const $ = s => document.querySelector(s);",
        "let v1LastPrice = null;",
        _func_src("renderV1Price"),
        "renderV1Price(%s);" % json.dumps(payload, ensure_ascii=False),
        "process.stdout.write(JSON.stringify({card: __nodes['#v1-price-out'].innerHTML}));",
    ])
    js = tmp_path / "render_alt_card.js"
    js.write_text(script, encoding="utf-8")
    proc = subprocess.run([NODE, str(js)], capture_output=True, text=True,
                          encoding="utf-8", timeout=60)
    assert proc.returncode == 0, "node 执行失败：%s" % proc.stderr
    return json.loads(proc.stdout)["card"]


def _block(card: str, el_id: str) -> str:
    m = re.search(r'id="%s"[^>]*>(.*?)</div>' % re.escape(el_id), card, re.S)
    assert m, "结果卡里没有 #%s" % el_id
    return re.sub(r"<[^>]+>", "", m.group(1))


def _alt_lines(card: str) -> list[str]:
    text = _block(card, "v1-alt-calibers")
    prefix = "对照口径（接口原文，不相加）："
    body = text[len(prefix):] if text.startswith(prefix) else text
    return [s.strip() for s in body.split("；") if s.strip()]


# ------------------------------------------------------------------ 真实形态
def test_comma_string_amounts_never_render_as_nan(tmp_path):
    card = _render(PRICE, tmp_path)
    assert "NaN" not in card
    assert "NaN" not in _block(card, "v1-alt-calibers")


def test_every_row_shows_label_A_labor_total_on_the_same_line(tmp_path):
    card = _render(PRICE, tmp_path)
    lines = _alt_lines(card)
    assert len(lines) == len(PRICE["alt_calibers"]), lines
    for alt in PRICE["alt_calibers"]:
        line = next((ln for ln in lines if ln.startswith(alt["label"])), None)
        assert line, "对照口径缺行：%s" % alt["label"]
        for field in ("A", "labor", "total"):
            assert alt[field] in line, "同一行缺 %s=%s：%s" % (field, alt[field], line)


def test_a629_base_row_keeps_its_own_closed_group(tmp_path):
    card = _render(PRICE, tmp_path)
    line = next(ln for ln in _alt_lines(card)
                if "A6-29" in ln and "库内基价" in ln)
    for value in ("5,246.48", "744.48", "6,938.11"):
        assert value in line, "A6-29 库内基价行缺 %s：%s" % (value, line)
    assert "8,634.87" not in line
    assert "6,529.52" not in line


def test_labor_adjusted_row_does_not_cross_pair_with_base_row(tmp_path):
    """接口同时给「库内基价」和「接人工」两行时，两组的数不得混到同一行。"""
    payload = dict(PRICE)
    payload["alt_calibers"] = [
        {"label": "单条/按件口径·A6-29·库内基价",
         "A": "5,246.48", "labor": "744.48", "total": "6,938.11"},
        {"label": "单条/按件口径·A6-29·接人工 64/78 后",
         "A": "6,529.52", "labor": "2,027.52", "total": "8,634.87"},
    ]
    lines = _alt_lines(_render(payload, tmp_path))
    base = next(ln for ln in lines if "库内基价" in ln)
    labor = next(ln for ln in lines if "接人工" in ln)
    assert ("5,246.48" in base and "744.48" in base and "6,938.11" in base), base
    assert ("6,529.52" in labor and "2,027.52" in labor and "8,634.87" in labor), labor
    assert "8,634.87" not in base
    assert "5,246.48" not in labor
    for line in lines:
        assert not ("5,246.48" in line and "8,634.87" in line), line
        assert not ("6,529.52" in line and "6,938.11" in line), line


def test_quantity_caliber_and_total_stay_intact(tmp_path):
    card = _render(PRICE, tmp_path)
    assert "按清单量折算口径" in _block(card, "v1-quantity")
    assert "26,354.39" in _block(card, "v1-amount")
