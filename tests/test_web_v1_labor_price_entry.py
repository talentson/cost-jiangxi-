# -*- coding: utf-8 -*-
"""T-20261125-001：工作台组价请求只在用户确认市场人工单价后才带 labor_price。

缺口（T-20261123-009 独立复核）：`v1Price()` 的请求体只有
`{"system_id": v1Meta.system_id}`，工作台没有让用户填写或确认市场人工单价的入口，
所以 /price 只回「库内基价」对照，没有「接人工」行。接口侧
`_parse_labor_price()` 已经支持 `{"tj2005": [23.5, 64], "zs2005": [33.5, 78]}`
这种形态，本单只改页面与测试。

本测试用 Node 执行 index.html 里**真实的**请求体构造函数，锁定三件事：
  · 未填写 / 未确认 / 清空后，请求体只有 system_id（与 009 行为一致）；
  · 用户确认 19# 样例（tj2005 23.5→64、zs2005 33.5→78）后，请求体带 labor_price；
  · 发出的形态能被后端 `_parse_labor_price()` 解析成同一组数。

没有 node 的机器跳过需要执行页面脚本的用例（不伪装通过）；静态结构用例照跑。
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tools.web.app import app
from tools.web.v1_workbench import _parse_labor_price

BASE = Path(__file__).resolve().parent.parent
INDEX = BASE / "tools" / "web" / "static" / "index.html"
NODE = shutil.which("node")

SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"
SYS13 = "jx-2013-2004"
LABOR_19 = {"tj2005": [23.5, 64], "zs2005": [33.5, 78]}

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


def _html() -> str:
    assert INDEX.is_file(), "前端静态页缺失：%s" % INDEX
    return INDEX.read_text(encoding="utf-8")


def _line(pattern: str, what: str) -> str:
    m = re.search(pattern, _html(), re.M)
    assert m, "找不到 %s 的源码（模式 %s）" % (what, pattern)
    return m.group(0)


def _func_src(name: str) -> str:
    """取顶层函数源码（函数体内部不写从第 0 列起的 `}`，保证这个切法够用）。"""
    html = _html()
    m = re.search(r"(?:async )?function %s\(([^)]*)\)\{(.*?)\n\}" % re.escape(name),
                  html, re.S)
    assert m, "找不到 %s 函数" % name
    return "function %s(%s){%s\n}" % (name, m.group(1), m.group(2))


def _nullary_src(name: str) -> str:
    html = _html()
    m = re.search(r"function %s\(\)\{(.*?)\n\}" % re.escape(name), html, re.S)
    assert m, "找不到 %s 函数" % name
    return "function %s(){" % name + m.group(1) + "\n}"


def _page_bodies(states: list[dict], tmp_path: Path) -> list[dict]:
    """在 Node 里执行页面真实的 v1PriceBody()，返回每种状态下的请求体。"""
    assert NODE is not None
    script = "\n".join([
        _line(r"^let v1Labor = .*$", "v1Labor 状态"),
        _func_src("v1LaborPair"),
        _nullary_src("v1LaborPayload"),
        _nullary_src("v1PriceBody"),
        "let v1Meta = {system_id: %s};" % json.dumps(SYS13),
        "const states = %s;" % json.dumps(states, ensure_ascii=False),
        "const out = states.map(s => { v1Labor = s; return v1PriceBody(); });",
        "process.stdout.write(JSON.stringify(out));",
    ])
    js = tmp_path / "v1_price_body.js"
    js.write_text(script, encoding="utf-8")
    proc = subprocess.run([NODE, str(js)], capture_output=True, text=True,
                          encoding="utf-8", timeout=60)
    assert proc.returncode == 0, "node 执行失败：%s" % proc.stderr
    return json.loads(proc.stdout)


def _client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(tmp_path / "v1_projects"))
    return TestClient(app)


def _import(client: TestClient) -> str:
    r = client.post("/api/v1/import", json={"path": SAMPLE_2013, "system_id": SYS13})
    assert r.status_code == 200, r.text
    return r.json()["project_id"]


def _price(client: TestClient, pid: str, body: dict):
    return client.post("/api/v1/projects/%s/price" % pid, json=body)


# ------------------------------------------------------------ 界面入口（静态）
def test_workbench_has_labor_inputs_and_explicit_confirm():
    body = _func_src("renderV1Workbench")
    for field_id in ("v1-labor-tj-rule", "v1-labor-tj-market",
                     "v1-labor-zs-rule", "v1-labor-zs-market"):
        assert 'id="%s"' % field_id in body, "工作台缺人工单价输入框 %s" % field_id
    assert 'id="v1-labor-confirmed"' in body, "没有「我确认」控件，用户无法显式确认"
    assert "确认" in body, "确认控件没有可读说明"
    assert "system_id" in body and "labor_price" in body, (
        "面板没有说明未确认时只发 system_id、不带 labor_price"
    )


def test_labor_inputs_have_no_prefilled_sample_values():
    """19# 的 64/78 只能由用户填写；页面不得预填成默认值自动发出。"""
    body = _func_src("renderV1Workbench")
    for banned in ('value="64"', 'value="78"', "value=\"23.5\"", "value=\"33.5\""):
        assert banned not in body, "工作台把样例人工单价预填成默认值：%s" % banned


def test_price_request_uses_the_confirm_aware_body_builder():
    body = _func_src("v1Price")
    assert re.search(r"const body = v1PriceBody\(\);", body), (
        "v1Price 没有用统一的请求体构造函数"
    )
    assert "JSON.stringify(body)" in body, "v1Price 没有发送构造出的请求体"
    assert '"labor_price"' not in body, "v1Price 里不应写死 labor_price"


# ---------------------------------------------- 请求体形态（执行真实页面代码）
@pytest.mark.skipif(NODE is None, reason="本机没有 node，无法执行页面脚本")
def test_unconfirmed_or_empty_body_carries_only_system_id(tmp_path):
    bodies = _page_bodies([EMPTY, FILLED_UNCONFIRMED, PARTIAL_CONFIRMED,
                           INVALID_CONFIRMED, CLEARED_AFTER_CONFIRM], tmp_path)
    for state, body in zip((EMPTY, FILLED_UNCONFIRMED, PARTIAL_CONFIRMED,
                            INVALID_CONFIRMED, CLEARED_AFTER_CONFIRM), bodies):
        assert body == {"system_id": SYS13}, (
            "未确认/未填齐/清空后仍带了 labor_price：state=%r body=%r" % (state, body)
        )


@pytest.mark.skipif(NODE is None, reason="本机没有 node，无法执行页面脚本")
def test_confirmed_sample_body_carries_labor_price_in_parseable_shape(tmp_path):
    body = _page_bodies([CONFIRMED_19], tmp_path)[0]
    assert body.get("system_id") == SYS13
    assert body.get("labor_price") == LABOR_19, "确认后 labor_price 形态不对：%r" % body

    parsed = _parse_labor_price(body["labor_price"])
    assert parsed == {"tj2005": (Decimal("23.5"), Decimal("64")),
                      "zs2005": (Decimal("33.5"), Decimal("78"))}, (
        "页面发出的形态后端解析不出同一组数：%r" % (parsed,)
    )


# ---------------------------------------------------- 接口回数（真跑，页面体直接喂）
def test_confirmed_body_yields_base_and_labor_rows_closed_groups(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)

    confirmed = _page_bodies([CONFIRMED_19], tmp_path)[0] if NODE else {
        "system_id": SYS13, "labor_price": LABOR_19}
    r = _price(client, pid, confirmed)
    assert r.status_code == 200, r.text
    alts = r.json()["alt_calibers"]

    base = next(a for a in alts if "A6-29" in a["label"] and "库内基价" in a["label"])
    labor = next(a for a in alts if "A6-29" in a["label"] and "接人工" in a["label"])
    assert (base["A"], base["labor"], base["total"]) == ("5,246.48", "744.48", "6,938.11"), base
    assert (labor["A"], labor["labor"], labor["total"]) == ("6,529.52", "2,027.52", "8,634.87"), labor
    for alt in alts:
        joined = " ".join(str(alt[k]) for k in ("A", "labor", "total"))
        assert not ("5,246.48" in joined and "8,634.87" in joined), alt
        assert not ("6,529.52" in joined and "6,938.11" in joined), alt


def test_unconfirmed_body_has_base_rows_only(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)

    empty = _page_bodies([EMPTY], tmp_path)[0] if NODE else {"system_id": SYS13}
    r = _price(client, pid, empty)
    assert r.status_code == 200, r.text
    alts = r.json()["alt_calibers"]
    assert alts, "未确认时也该有「库内基价」对照"
    assert all("接人工" not in a["label"] for a in alts), (
        "未确认时出现了「接人工」行：%s" % [a["label"] for a in alts]
    )
    assert all("库内基价" in a["label"] for a in alts), alts
