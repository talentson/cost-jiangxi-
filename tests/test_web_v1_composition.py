# -*- coding: utf-8 -*-
"""编制台阶段 3.1：全费构成能保存、再打开，并通过只读接口返回源表构成。"""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tools.web.app import app

MEIRONG_JIANZHU = (
    "samples/GBQ样本/景德镇市二手车交易市场项目(0)/汽车美容厅/"
    "汽车美容厅-建筑/汽车美容厅-建筑.xlsx"
)
SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"

SPOTS = {
    "010101001005": {
        "labor": "0.08",
        "material": "0",
        "machine": "1.21",
        "overhead": "0.02",
        "profit": "0.01",
        "measure": "0.01",
        "statutory": "0.19",
        "vat": "0.14",
        "total": "1.66",
    },
    "011703001005": {
        "labor": "0",
        "material": "0",
        "machine": "15.48",
        "overhead": "0",
        "profit": "0",
        "measure": "0",
        "statutory": "2.45",
        "vat": "1.61",
        "total": "19.54",
    },
    "01B010": {
        "labor": "3.19",
        "material": "4.08",
        "machine": "0.87",
        "overhead": "0.75",
        "profit": "0.48",
        "measure": "0.53",
        "statutory": "0.63",
        "vat": "0.95",
        "total": "11.48",
    },
}


def _client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(tmp_path / "v1_projects"))
    return TestClient(app)


def _comp_fields(comp: dict) -> dict:
    return {k: comp[k] for k in SPOTS["010101001005"]}


def test_import_reload_keeps_quanfei_composition(tmp_path, monkeypatch):
    assert Path(MEIRONG_JIANZHU).is_file()
    client = _client(tmp_path, monkeypatch)
    r = client.post("/api/v1/import", json={
        "path": MEIRONG_JIANZHU,
        "system_id": "jx-2013-2004",
    })
    assert r.status_code == 200, r.text
    pid = r.json()["project_id"]
    assert r.json()["bill_count"] == 35

    listed = client.get("/api/v1/projects/%s/bills" % pid)
    assert listed.status_code == 200, listed.text
    bills = listed.json()["bills"]
    assert len(bills) == 35
    by_code = {b["code"]: b for b in bills}
    assert all(b.get("source_composition") is not None for b in bills)

    for code, expected in SPOTS.items():
        got = _comp_fields(by_code[code]["source_composition"])
        assert got == expected, f"列表 {code} 构成与源表-03 不一致：{got}"
        detail = client.get("/api/v1/projects/%s/bills/%s" % (pid, code))
        assert detail.status_code == 200, detail.text
        body = detail.json()
        assert _comp_fields(body["source_composition"]) == expected
        assert "source_price" in body and "source_amount" in body

    # 平整场地单价、合价仍是表-08 全费口径
    site = by_code["010101001005"]
    assert site["source_price"] == "1.66"
    assert site["source_amount"] == "811.59"


def test_rewrite_quotas_keeps_composition(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    r = client.post("/api/v1/import", json={
        "path": MEIRONG_JIANZHU,
        "system_id": "jx-2013-2004",
    })
    assert r.status_code == 200, r.text
    pid = r.json()["project_id"]
    put = client.put(
        "/api/v1/projects/%s/bills/010101001005/quotas" % pid,
        json={"quotas": [{"no": "1-134", "name": "机械平整场地", "unit": "100m2", "qty": "0.01"}]},
    )
    assert put.status_code == 200, put.text
    body = put.json()
    assert body["quota_status"] == "已挂"
    assert _comp_fields(body["source_composition"]) == SPOTS["010101001005"]

    again = client.get("/api/v1/projects/%s/bills/010101001005" % pid)
    assert again.status_code == 200, again.text
    assert _comp_fields(again.json()["source_composition"]) == SPOTS["010101001005"]


def test_import_without_table03_composition_is_null(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    r = client.post("/api/v1/import", json={
        "path": SAMPLE_2013,
        "system_id": "jx-2013-2004",
    })
    assert r.status_code == 200, r.text
    pid = r.json()["project_id"]
    listed = client.get("/api/v1/projects/%s/bills" % pid)
    assert listed.status_code == 200, listed.text
    bills = listed.json()["bills"]
    assert len(bills) == 5
    assert all(b.get("source_composition") is None for b in bills)
    detail = client.get("/api/v1/projects/%s/bills/%s" % (pid, bills[0]["code"]))
    assert detail.status_code == 200, detail.text
    assert detail.json()["source_composition"] is None
