# -*- coding: utf-8 -*-
"""编制台阶段 4.4.2：源表分析能保存、再打开，并通过接口作为源表字段返回。

不改页面，不把源表分析写入套法，不改取费公式，不把 91/102 升为官方单价。
quota_status 仍只根据 quotas 判断。列表只给摘要，详情给源表分析对象。
"""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tools.web.app import app

MEIRONG_JIANZHU = (
    "samples/GBQ样本/景德镇市二手车交易市场项目(0)/汽车美容厅/"
    "汽车美容厅-建筑/汽车美容厅-建筑.xlsx"
)
SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"

ANALYSIS_KEYS = (
    "labor",
    "material",
    "machine",
    "overhead_and_profit",
    "measure",
    "statutory",
    "tax",
)
EIGHT_ITEM_KEYS = ("overhead", "profit", "vat")

SPOT_SOURCE_QUOTA = {
    "no": "1-134",
    "name": "机械平整场地",
    "unit": "100m2",
    "qty": "4.8891",
    "price": "166.23",
    "amount": "812.72",
    "composition": {
        "labor": "7.74",
        "material": "0",
        "machine": "121.22",
        "overhead": "1.81",
        "profit": "1.16",
        "measure": "1.27",
        "statutory": "19.3",
        "vat": "13.73",
        "total": "166.23",
    },
}

SPOT_ANALYSIS_RATES = {
    "labor": "7.74",
    "material": "0",
    "machine": "121.22",
    "overhead_and_profit": "2.97",
    "measure": "1.27",
    "statutory": "19.3",
    "tax": "13.73",
}

SPOT_ANALYSIS_AMOUNTS = {
    "labor": "0.08",
    "material": "0",
    "machine": "1.21",
    "overhead_and_profit": "0.03",
    "measure": "0.01",
    "statutory": "0.19",
    "tax": "0.14",
}

BILL_COMPOSITION_010101001005 = {
    "labor": "0.08",
    "material": "0",
    "machine": "1.21",
    "overhead": "0.02",
    "profit": "0.01",
    "measure": "0.01",
    "statutory": "0.19",
    "vat": "0.14",
    "total": "1.66",
}


def _client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(tmp_path / "v1_projects"))
    return TestClient(app)


def _comp_fields(comp: dict) -> dict:
    keys = ("labor", "material", "machine", "overhead", "profit", "measure", "statutory", "vat", "total")
    return {k: comp[k] for k in keys}


def _quota_fields(item: dict) -> dict:
    out = {k: item[k] for k in ("no", "name", "unit", "qty", "price", "amount")}
    assert item.get("composition") is not None
    out["composition"] = _comp_fields(item["composition"])
    return out


def _analysis_comp_fields(comp: dict) -> dict:
    assert all(k in comp for k in ANALYSIS_KEYS), f"分析构成缺合并字段：{comp}"
    assert all(k not in comp for k in EIGHT_ITEM_KEYS), f"分析构成被拆成八项：{comp}"
    return {k: comp[k] for k in ANALYSIS_KEYS}


def _import_jianzhu(client: TestClient) -> str:
    assert Path(MEIRONG_JIANZHU).is_file(), f"缺少样例：{MEIRONG_JIANZHU}"
    r = client.post("/api/v1/import", json={
        "path": MEIRONG_JIANZHU,
        "system_id": "jx-2013-2004",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["bill_count"] == 35
    return body["project_id"]


def _assert_spot_analysis(analysis):
    assert analysis is not None
    assert analysis["day_rate_labels"] == ["综合工日91元/工日"]
    assert len(analysis["quotas"]) == 1
    quota = analysis["quotas"][0]
    assert quota["no"] == "1-134"
    assert quota["name"] == "机械平整场地"
    assert quota["unit"] == "100m2"
    assert quota["qty"] == "0.01"
    assert _analysis_comp_fields(quota["unit_rates"]) == SPOT_ANALYSIS_RATES
    assert _analysis_comp_fields(quota["amounts"]) == SPOT_ANALYSIS_AMOUNTS
    assert analysis.get("unit_price") == "1.66"
    assert isinstance(analysis.get("materials"), list)


def test_import_reload_keeps_source_analysis(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import_jianzhu(client)

    listed = client.get("/api/v1/projects/%s/bills" % pid)
    assert listed.status_code == 200, listed.text
    bills = listed.json()["bills"]
    assert len(bills) == 35
    assert all(isinstance(b.get("source_analysis_present"), bool) for b in bills)
    assert all(isinstance(b.get("source_analysis_quota_count"), int) for b in bills)
    assert all(b["source_analysis_present"] for b in bills)
    assert all(b["source_analysis_quota_count"] > 0 for b in bills)
    assert sum(b["source_analysis_quota_count"] for b in bills) == 54
    assert all("source_analysis" not in b for b in bills)

    site = next(b for b in bills if b["code"] == "010101001005")
    assert site["source_analysis_present"] is True
    assert site["source_analysis_quota_count"] == 1
    assert site["quota_status"] == ("已挂" if site["quotas"] else "缺套法")
    assert _comp_fields(site["source_composition"]) == BILL_COMPOSITION_010101001005

    detail = client.get("/api/v1/projects/%s/bills/010101001005" % pid)
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["quota_status"] == ("已挂" if body["quotas"] else "缺套法")
    _assert_spot_analysis(body["source_analysis"])
    assert _quota_fields(body["source_quotas"][0]) == SPOT_SOURCE_QUOTA
    assert body["source_quotas"][0]["qty"] == "4.8891"
    assert _comp_fields(body["source_composition"]) == BILL_COMPOSITION_010101001005

    # 再打开（重新读工程 JSON）后源表分析仍在，且未写进套法数量口径
    again = client.get("/api/v1/projects/%s/bills" % pid)
    assert again.status_code == 200, again.text
    bills2 = again.json()["bills"]
    assert len(bills2) == 35
    assert sum(b["source_analysis_quota_count"] for b in bills2) == 54
    assert all("source_analysis" not in b for b in bills2)
    detail2 = client.get("/api/v1/projects/%s/bills/010101001005" % pid)
    got = detail2.json()
    _assert_spot_analysis(got["source_analysis"])
    assert got["source_quotas"][0]["qty"] == "4.8891"


def test_rewrite_quotas_keeps_source_analysis_and_source_quotas(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import_jianzhu(client)
    put = client.put(
        "/api/v1/projects/%s/bills/010101001005/quotas" % pid,
        json={"quotas": [{"no": "1-134", "name": "机械平整场地", "unit": "100m2", "qty": "0.01"}]},
    )
    assert put.status_code == 200, put.text
    body = put.json()
    assert body["quota_status"] == "已挂"
    assert any(q["no"] == "1-134" for q in body["quotas"])
    _assert_spot_analysis(body["source_analysis"])
    assert _quota_fields(body["source_quotas"][0]) == SPOT_SOURCE_QUOTA
    assert _comp_fields(body["source_composition"]) == BILL_COMPOSITION_010101001005

    again = client.get("/api/v1/projects/%s/bills/010101001005" % pid)
    assert again.status_code == 200, again.text
    got = again.json()
    assert got["quota_status"] == "已挂"
    assert any(q["no"] == "1-134" for q in got["quotas"])
    _assert_spot_analysis(got["source_analysis"])
    assert _quota_fields(got["source_quotas"][0]) == SPOT_SOURCE_QUOTA
    assert _comp_fields(got["source_composition"]) == BILL_COMPOSITION_010101001005

    listed = client.get("/api/v1/projects/%s/bills" % pid)
    assert listed.status_code == 200, listed.text
    site = next(b for b in listed.json()["bills"] if b["code"] == "010101001005")
    assert site["source_analysis_present"] is True
    assert site["source_analysis_quota_count"] == 1
    assert site["quota_status"] == "已挂"
    assert "source_analysis" not in site
    assert "source_quotas" not in site


def test_import_19_source_analysis_empty_keeps_table09(tmp_path, monkeypatch):
    assert Path(SAMPLE_2013).is_file(), f"缺少样例：{SAMPLE_2013}"
    client = _client(tmp_path, monkeypatch)
    r = client.post("/api/v1/import", json={
        "path": SAMPLE_2013,
        "system_id": "jx-2013-2004",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    pid = body["project_id"]
    assert body["bill_count"] == 5
    assert body["quota_attached"] == 4
    assert body["quota_missing"] == 1

    listed = client.get("/api/v1/projects/%s/bills" % pid)
    assert listed.status_code == 200, listed.text
    bills = listed.json()["bills"]
    assert len(bills) == 5
    assert all(b.get("source_analysis_present") is False for b in bills)
    assert all(b.get("source_analysis_quota_count") == 0 for b in bills)
    assert all("source_analysis" not in b for b in bills)
    assert all(b.get("source_quota_count") == 0 for b in bills)
    assert sum(1 for b in bills if b["quota_status"] == "已挂") == 4
    assert sum(len(b["quotas"]) for b in bills) == 6
    assert any(q["no"] == "B1-204" for b in bills for q in b["quotas"])

    for bill in bills:
        detail = client.get("/api/v1/projects/%s/bills/%s" % (pid, bill["code"]))
        assert detail.status_code == 200, detail.text
        got = detail.json()
        assert got["source_analysis"] is None
        assert got["source_quotas"] == []
        assert got["quota_status"] == bill["quota_status"]

