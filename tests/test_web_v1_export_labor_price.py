# -*- coding: utf-8 -*-
"""导出请求与组价共用确认态：已确认时带同一份 labor_price，未确认仍只发 system_id。

缺口（T-20261126-001 独立复核）：`v1Export()` 的请求体仍是
`JSON.stringify({system_id: v1Meta.system_id})`，所以即使用户已在工作台确认
市场人工单价，导出仍只出「库内基价」，没有「接人工」行。接口侧
`export_pack_route` 已把 `labor_price` 交给 `price_project` 与
`_single_caliber_alts()`，本单只改页面导出请求体与本测试，不改接口，
也不改 T-20261123-002 / 007 的 `tests/test_web_v1_export_entry.py`。

为保持 007 的静态断言仍然成立：
  · `v1Export` 源码须保留 `JSON.stringify({system_id` 这段字面量；
  · 不得在 `v1Export` 函数体内写死 `"labor_price"` 或 `"alt_calibers"`；
  · 已确认的 labor_price 只能通过展开 `v1PriceBody()` 并入请求体。

本测试用 Node 执行页面里真实的 `v1PriceBody()`，再按 `v1Export` 的写法合并，
锁定未确认只有 system_id、确认后带与组价相同的 labor_price。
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


def _func_src(name: str) -> str:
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


def _line(pattern: str, what: str) -> str:
    m = re.search(pattern, _html(), re.M)
    assert m, "找不到 %s 的源码（模式 %s）" % (what, pattern)
    return m.group(0)


def _export_bodies(states: list[dict], tmp_path: Path) -> list[dict]:
    """按 v1Export 的真实写法合并 v1PriceBody()，返回每种状态下的导出请求体。"""
    assert NODE is not None
    script = "\n".join([
        _line(r"^let v1Labor = .*$", "v1Labor 状态"),
        _func_src("v1LaborPair"),
        _nullary_src("v1LaborPayload"),
        _nullary_src("v1PriceBody"),
        "let v1Meta = {system_id: %s};" % json.dumps(SYS13),
        "const states = %s;" % json.dumps(states, ensure_ascii=False),
        "const out = states.map(s => {",
        "  v1Labor = s;",
        "  return {system_id: v1Meta.system_id, ...v1PriceBody()};",
        "});",
        "process.stdout.write(JSON.stringify(out));",
    ])
    js = tmp_path / "v1_export_body.js"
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


def _export(client: TestClient, pid: str, body: dict):
    return client.post("/api/v1/projects/%s/export" % pid, json=body)


# ------------------------------------------------------------ 界面入口（静态）
def test_export_reuses_price_body_without_hardcoding_labor_price():
    body = _func_src("v1Export")
    assert "JSON.stringify({system_id" in body, (
        "v1Export 应保留 JSON.stringify({system_id，以免 007 静态断言失败"
    )
    assert "...v1PriceBody()" in body, "v1Export 没有并入与组价相同的 v1PriceBody()"
    assert '"labor_price"' not in body, "v1Export 里不应写死 labor_price"
    assert '"alt_calibers"' not in body, "客户端不许把对照口径传上去"


def test_export_preview_renderer_unchanged_hooks():
    """预览仍只照抄导出响应，本单不改 renderV1Export。"""
    body = _func_src("renderV1Export")
    assert "r.qty_basis" in body
    assert "r.alt_calibers" in body
    for field in ("a.A", "a.labor", "a.total"):
        assert field in body, "对照口径预览漏了 %s" % field


# ---------------------------------------------- 请求体形态（执行真实页面代码）
@pytest.mark.skipif(NODE is None, reason="本机没有 node，无法执行页面脚本")
def test_unconfirmed_export_body_carries_only_system_id(tmp_path):
    states = [EMPTY, FILLED_UNCONFIRMED, PARTIAL_CONFIRMED,
              INVALID_CONFIRMED, CLEARED_AFTER_CONFIRM]
    bodies = _export_bodies(states, tmp_path)
    for state, body in zip(states, bodies):
        assert body == {"system_id": SYS13}, (
            "未确认/未填齐/清空后导出仍带了 labor_price：state=%r body=%r" % (state, body)
        )


@pytest.mark.skipif(NODE is None, reason="本机没有 node，无法执行页面脚本")
def test_confirmed_export_body_matches_price_payload(tmp_path):
    body = _export_bodies([CONFIRMED_19], tmp_path)[0]
    assert body.get("system_id") == SYS13
    assert body.get("labor_price") == LABOR_19, "确认后导出 labor_price 形态不对：%r" % body
    parsed = _parse_labor_price(body["labor_price"])
    assert parsed == {"tj2005": (Decimal("23.5"), Decimal("64")),
                      "zs2005": (Decimal("33.5"), Decimal("78"))}, (
        "页面导出形态后端解析不出同一组数：%r" % (parsed,)
    )


# ---------------------------------------------------- 接口回数（真跑，页面体直接喂）
def test_confirmed_export_body_yields_closed_labor_rows(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    confirmed = _export_bodies([CONFIRMED_19], tmp_path)[0] if NODE else {
        "system_id": SYS13, "labor_price": LABOR_19}
    r = _export(client, pid, confirmed)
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


def test_unconfirmed_export_body_has_base_rows_only(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    empty = _export_bodies([EMPTY], tmp_path)[0] if NODE else {"system_id": SYS13}
    r = _export(client, pid, empty)
    assert r.status_code == 200, r.text
    alts = r.json()["alt_calibers"]
    assert alts, "未确认导出也应有「库内基价」对照"
    assert all("接人工" not in a["label"] for a in alts), (
        "未确认导出出现了「接人工」行：%s" % [a["label"] for a in alts]
    )
    assert all("库内基价" in a["label"] for a in alts), alts
