# -*- coding: utf-8 -*-
"""T-20261123-003：组价接口必须补上 `alt_calibers`，与导出路由同一套构造。

T-20261123-002 交付的是结果区导出入口，`POST /api/v1/projects/{id}/price`
仍只有 `qty_basis`，没有对照口径。本单只补接口：

  · `alt_calibers` 必须常驻响应，无对照数时是空列表，不得缺席、不得为 null；
  · 复用导出路由的 `_single_caliber_alts()`，不另写一套、不写死 19# 楼的数；
  · 请求带人工单价时，「库内基价」与「接人工」分列，同一行的 A/人工/总价
    是同一次单条复算；
  · 19# 已公布锚：库内基价 5,246.48 / 744.48 / 6,938.11；接人工后
    6,529.52 / 2,027.52 / 8,634.87。两行各自闭合，不得把 5,246.48 与 8,634.87
    写成一对。
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from tools.reports.export_pack import QTY_BASIS_LIST
from tools.web.app import app

SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"
SYS13 = "jx-2013-2004"
PROF13 = "金属结构制作安装工程"
LABOR_19 = {"tj2005": [23.5, 64], "zs2005": [33.5, 78]}

ALT_KEYS = {"label", "A", "labor", "total"}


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


def _a629_rows(alts: list[dict]) -> tuple[dict, dict]:
    """取 A6-29 的库内基价行与接人工行；缺一行就抛断言。"""
    a629 = [a for a in alts if "A6-29" in str(a.get("label") or "")]
    assert a629, "对照口径里没有 A6-29：%s" % [a.get("label") for a in alts]
    base = next((a for a in a629 if "库内基价" in str(a["label"])), None)
    labor = next((a for a in a629 if "接人工" in str(a["label"])), None)
    return base, labor


def test_price_response_carries_alt_calibers(tmp_path, monkeypatch):
    """不带人工单价：`alt_calibers` 常驻且逐行四字段，A6-29 库内基价行闭合。"""
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)

    r = _price(client, pid)
    assert r.status_code == 200, r.text
    body = r.json()

    assert "alt_calibers" in body, "组价响应没有对照口径字段：%s" % sorted(body)
    alts = body["alt_calibers"]
    assert alts is not None, "alt_calibers 不得为 null；无对照数时应为空列表"
    assert isinstance(alts, list) and alts, "19# 已挂定额，应有对照数：%s" % body
    for alt in alts:
        assert ALT_KEYS <= set(alt), "对照行字段不齐：%s" % alt
    assert body["qty_basis"] == QTY_BASIS_LIST, body["qty_basis"]

    base, labor = _a629_rows(alts)
    assert base is not None, "缺 A6-29 库内基价行：%s" % alts
    assert base["A"] == "5,246.48", base
    assert base["labor"] == "744.48", base
    assert base["total"] == "6,938.11", base
    # 没接人工时不冒充接人工：整份响应不得出现 8,634.87 这个数
    assert "8,634.87" not in str(alts), alts


def test_price_alt_calibers_split_base_and_labor_rows(tmp_path, monkeypatch):
    """带人工单价：同一 A6-29 分成两行，各行是一次独立复算，不得跨行拼数。"""
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)

    r = _price(client, pid, labor_price=LABOR_19)
    assert r.status_code == 200, r.text
    body = r.json()

    alts = body["alt_calibers"]
    assert isinstance(alts, list) and alts, body
    base, labor = _a629_rows(alts)
    assert base is not None and labor is not None, "库内基价与接人工必须分列：%s" % alts

    assert base["A"] == "5,246.48", base
    assert base["labor"] == "744.48", base
    assert base["total"] == "6,938.11", base
    assert "8,634.87" not in str(base), "5,246.48 与 8,634.87 被写成同一对：%s" % base

    assert labor["A"] == "6,529.52", labor
    assert labor["labor"] == "2,027.52", labor
    assert labor["total"] == "8,634.87", labor
    assert "5,246.48" not in str(labor), "接人工行混入库内基价：%s" % labor

    assert body["qty_basis"] == QTY_BASIS_LIST, body["qty_basis"]


def test_price_and_export_report_same_alt_calibers(tmp_path, monkeypatch):
    """同一工程、同一请求：组价与导出报出的对照口径必须逐项相同。"""
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)

    priced = _price(client, pid, labor_price=LABOR_19)
    assert priced.status_code == 200, priced.text
    price_body = priced.json()

    exported = client.post(
        "/api/v1/projects/%s/export" % pid,
        json={"system_id": SYS13, "profession": PROF13, "labor_price": LABOR_19},
    )
    assert exported.status_code == 200, exported.text
    export_body = exported.json()

    assert price_body["qty_basis"] == export_body["qty_basis"] == QTY_BASIS_LIST
    assert price_body["alt_calibers"] == export_body["alt_calibers"], (
        price_body["alt_calibers"], export_body["alt_calibers"])


def test_price_alt_calibers_empty_list_when_no_total(tmp_path, monkeypatch):
    """不出数时字段仍在，值为空列表——不缺席、不 null、不补造数字。"""
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)

    listed = client.get("/api/v1/projects/%s/bills" % pid).json()["bills"]
    for bill in listed:
        put = client.put(
            "/api/v1/projects/%s/bills/%s/quotas" % (pid, bill["code"]),
            json={"system_id": SYS13,
                  "quotas": [{"no": "ZZ-9999", "name": "不存在的定额",
                              "unit": "m2", "qty": "1"}]},
        )
        assert put.status_code == 200, put.text

    r = _price(client, pid)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] in (None, ""), body.get("total_status")
    assert "alt_calibers" in body, sorted(body)
    assert body["alt_calibers"] == [], body["alt_calibers"]
    assert body["qty_basis"] == QTY_BASIS_LIST, body["qty_basis"]
