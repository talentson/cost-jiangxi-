# -*- coding: utf-8 -*-
"""T-20261122-007：组价接口必须报出「数量口径」，且与导出路由同一口径。

DSH 004 §四.2 的缺口：`POST /api/v1/projects/{id}/price` 只给 `total_status`
（价格口径「定额价口径」），没有说这个总价按哪套工程量算出来，页面只能写
「原样显示」，说不出 26,354.39 是「按清单量折算」还是别的口径。

本单把字段名写死为 `qty_basis`（与导出路由响应同名同值），值为
`QTY_BASIS_LIST`＝「按清单量折算口径」：
  · 本路由用表-08 清单量组价，口径是数学事实，不随请求变，也不得留空；
  · 出不出数（total 是否为 None）都不影响「按哪套量算」这件事；
  · 组价路由与导出路由必须报同一个字符串，页面/文书不能一页两口径。
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from tools.reports.export_pack import QTY_BASIS_LIST
from tools.web.app import app

SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"
SYS13 = "jx-2013-2004"
PROF13 = "金属结构制作安装工程"


def _client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(tmp_path / "v1_projects"))
    return TestClient(app)


def _import(client: TestClient, system_id: str = SYS13) -> str:
    r = client.post("/api/v1/import", json={"path": SAMPLE_2013, "system_id": system_id})
    assert r.status_code == 200, r.text
    return r.json()["project_id"]


def _price(client: TestClient, pid: str, **extra):
    payload = {"system_id": SYS13, "profession": PROF13}
    payload.update(extra)
    return client.post("/api/v1/projects/%s/price" % pid, json=payload)


def test_price_response_carries_quantity_basis(tmp_path, monkeypatch):
    """组价响应必须有非空的 `qty_basis`，且是本路由真正采用的口径。"""
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)

    r = _price(client, pid)
    assert r.status_code == 200, r.text
    body = r.json()

    assert "qty_basis" in body, "组价响应没有数量口径字段：%s" % sorted(body)
    assert body["qty_basis"], "数量口径字段不得为空"
    assert body["qty_basis"] == QTY_BASIS_LIST, body["qty_basis"]
    assert "按清单量折算" in body["qty_basis"], body["qty_basis"]


def test_quantity_basis_is_reported_even_when_no_total(tmp_path, monkeypatch):
    """不出数（total=None）时，也要说清按哪套量算——否则页面只能写「未标注」。"""
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)

    # 把所有清单都挂成不存在的定额，强制「一条价都没取到」→ total 为 None。
    listed = client.get("/api/v1/projects/%s/bills" % pid).json()["bills"]
    for b in listed:
        put = client.put(
            "/api/v1/projects/%s/bills/%s/quotas" % (pid, b["code"]),
            json={"system_id": SYS13,
                  "quotas": [{"no": "ZZ-9999", "name": "不存在的定额",
                              "unit": "m2", "qty": "1"}]},
        )
        assert put.status_code == 200, put.text

    body = _price(client, pid).json()
    assert body["total"] in (None, ""), body["total_status"]
    assert body["qty_basis"] == QTY_BASIS_LIST, body


def test_price_and_export_report_same_quantity_basis(tmp_path, monkeypatch):
    """组价路由与导出路由对同一件必须报同一口径，不能一页两口径。"""
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)

    # 用建筑工程口径能出数（既有 test_web_v1_price 的 27,823.86 那条路）。
    priced = _price(client, pid, profession="建筑工程")
    assert priced.status_code == 200, priced.text
    price_body = priced.json()

    exported = client.post("/api/v1/projects/%s/export" % pid,
                           json={"system_id": SYS13, "profession": "建筑工程"})
    assert exported.status_code == 200, exported.text
    export_body = exported.json()

    assert price_body["qty_basis"] == QTY_BASIS_LIST, price_body["qty_basis"]
    assert export_body["qty_basis"] == QTY_BASIS_LIST, export_body["qty_basis"]
    assert price_body["qty_basis"] == export_body["qty_basis"]
