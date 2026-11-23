# -*- coding: utf-8 -*-
"""T-20261123-002：组价结果区接导出入口，预览与新出件带同一套口径。

缺口（DSH T-20261122-006 回执 §四.2）：`renderV1Price` 能原样显示 `qty_basis` /
`alt_calibers`，但组价结果区没有入口调用已有的
`POST /api/v1/projects/{id}/export`，所以「导出件里带的对照口径」这条链路在界面上断着。

本单只做「挂入口 + 原样展示导出响应」，不重做 005/007 已收口的导出算法：
  · 入口只提交 `system_id`，不许把对照数字或口径从客户端传上去；
  · 预览必须照抄导出响应的 `qty_basis`，并逐行列出 `alt_calibers` 的标签 / A / 人工 / 总价；
  · 单条/按件的两组数各自闭合：5,246.48 与 8,634.87 不得出现在同一行。
"""
from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from tools.reports.export_pack import QTY_BASIS_LIST, QTY_BASIS_SINGLE
from tools.web.app import app

BASE = Path(__file__).resolve().parent.parent
INDEX = BASE / "tools" / "web" / "static" / "index.html"

SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"
SYS13 = "jx-2013-2004"
LABOR_19 = {"tj2005": [23.5, 64], "zs2005": [33.5, 78]}
MONEY = re.compile(r"^\d{1,3}(,\d{3})*\.\d{2}$")


def _html() -> str:
    assert INDEX.is_file(), "前端静态页缺失：%s" % INDEX
    return INDEX.read_text(encoding="utf-8")


def _func_body(name: str) -> str:
    """取函数体（函数体内部不写从第 0 列起的 `}`，保证这个切法够用）。"""
    m = re.search(r"(?:async )?function %s\([^)]*\)\{(.*?)\n\}" % re.escape(name),
                  _html(), re.S)
    assert m, "找不到 %s 函数体" % name
    return m.group(1)


def _client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(tmp_path / "v1_projects"))
    return TestClient(app)


def _import(client: TestClient) -> str:
    r = client.post("/api/v1/import", json={"path": SAMPLE_2013, "system_id": SYS13})
    assert r.status_code == 200, r.text
    return r.json()["project_id"]


def _price(client: TestClient, pid: str):
    # 与页面 v1Price 提交的一致：只给 system_id，专业由工程注释 Trade 决定。
    return client.post("/api/v1/projects/%s/price" % pid, json={"system_id": SYS13})


def _export(client: TestClient, pid: str, **extra):
    payload = {"system_id": SYS13}
    payload.update(extra)
    return client.post("/api/v1/projects/%s/export" % pid, json=payload)


# ------------------------------------------------------------ 界面入口（静态）
def test_price_area_has_export_entry_wired_to_existing_route():
    body = _func_body("renderV1Price")
    assert 'id="v1-export"' in body, "组价结果区没有导出入口按钮"
    assert 'id="v1-export-out"' in body, "没有放导出预览的位置"

    # 点击分派必须落到已有的 /export，不许另写一个出件实现
    html = _html()
    assert re.search(r'closest\([^)]*\.v1-export', html), "导出按钮没有点击分派"
    assert re.search(r'encodeURIComponent\(v1Pid\)\s*\+\s*"/export"', html), (
        "导出调用没有指向 /api/v1/projects/{id}/export"
    )


def test_export_preview_keeps_qty_basis_and_every_alt_field():
    body = _func_body("renderV1Export")
    assert "r.qty_basis" in body, "预览没有照抄导出响应的 qty_basis"
    assert 'id="v1-export-caliber"' in body, "数量口径缺稳定钩子"
    assert "r.alt_calibers" in body, "预览没有读 alt_calibers"
    assert 'id="v1-export-alt"' in body, "对照口径缺稳定钩子"
    # 三件套字段逐列列出：只显示一个 total 会把「A / 人工 / 总价」这组闭合关系拆掉
    for field in ("a.A", "a.labor", "a.total"):
        assert field in body, "对照口径预览漏了 %s" % field
    assert "不相加" in body, "对照口径必须写明不相加"


def test_export_request_carries_no_client_caliber_numbers():
    body = _func_body("v1Export")
    assert '"alt_calibers"' not in body, "客户端不许把对照口径传上去"
    assert "JSON.stringify({system_id" in body, "导出只应提交 system_id，由路由现算"
    assert '"labor_price"' not in body, "页面不应替工程决定人工单价"


# ------------------------------------------------------------ 接口口径（真跑）
def test_export_from_result_area_reports_same_basis_and_full_alt_rows(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)

    priced = _price(client, pid)
    assert priced.status_code == 200, priced.text
    exported = _export(client, pid)
    assert exported.status_code == 200, exported.text

    price_body, export_body = priced.json(), exported.json()
    assert price_body["qty_basis"] == QTY_BASIS_LIST, price_body["qty_basis"]
    assert export_body["qty_basis"] == price_body["qty_basis"], (
        "预览/新出件的口径与组价接口不一致：%r vs %r"
        % (export_body["qty_basis"], price_body["qty_basis"])
    )

    alts = export_body["alt_calibers"]
    assert alts, "导出响应没给对照口径，预览只能空白"
    labels = [a["label"] for a in alts]
    assert len(set(labels)) == len(labels), "对照口径标签重复：%s" % labels
    for alt in alts:
        assert QTY_BASIS_SINGLE in alt["label"], alt
        assert MONEY.match(alt["A"] or ""), "对照 A 缺失或不是金额：%s" % alt
        assert MONEY.match(alt["total"] or ""), "对照总价缺失或不是金额：%s" % alt
        assert alt["labor"] == "" or MONEY.match(alt["labor"]), alt


def test_alt_rows_stay_closed_groups_never_cross_paired(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)

    r = _export(client, pid, labor_price=LABOR_19)
    assert r.status_code == 200, r.text
    alts = r.json()["alt_calibers"]

    base = next(a for a in alts if "A6-29" in a["label"] and "库内基价" in a["label"])
    labor = next(a for a in alts if "A6-29" in a["label"] and "接人工" in a["label"])
    assert (base["A"], base["labor"], base["total"]) == ("5,246.48", "744.48", "6,938.11"), base
    assert (labor["A"], labor["labor"], labor["total"]) == ("6,529.52", "2,027.52", "8,634.87"), labor

    for alt in alts:
        joined = " ".join(str(alt[k]) for k in ("A", "labor", "total"))
        assert not ("5,246.48" in joined and "8,634.87" in joined), (
            "库内基价的 A 与接人工后的总价被写成同一组：%s" % alt
        )
        assert not ("6,529.52" in joined and "6,938.11" in joined), (
            "接人工后的 A 与库内基价的总价被写成同一组：%s" % alt
        )


def test_client_supplied_alt_numbers_are_ignored(tmp_path, monkeypatch):
    """路由自己现算对照数；客户端塞进来的数字不得改变响应。"""
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)

    clean = _export(client, pid).json()["alt_calibers"]
    fake = [{"label": "%s·FAKE" % QTY_BASIS_SINGLE, "A": "1.00",
             "labor": "2.00", "total": "3.00"}]
    polluted = _export(client, pid, alt_calibers=fake).json()["alt_calibers"]
    assert polluted == clean, "客户端传入的对照数字被采信了"
    assert all("FAKE" not in a["label"] for a in polluted), polluted
