# -*- coding: utf-8 -*-
"""v1 编制台：导入已导出的表-08/表-09，绑定体系，列出清单和已有套法。"""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tools.web.app import app

SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"
GLD = Path("out/gld.sqlite")


def _client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(tmp_path / "v1_projects"))
    return TestClient(app)


def test_import_exported_tables_binds_system_and_counts_quotas(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    mtime = GLD.stat().st_mtime if GLD.exists() else None
    r = client.post("/api/v1/import", json={
        "path": SAMPLE_2013,
        "system_id": "jx-2013-2004",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["system_id"] == "jx-2013-2004"
    assert body["bill_count"] > 0
    assert "quota_attached" in body and "quota_missing" in body
    assert body["status"] != "可用"
    assert body["bill_count"] == 5
    assert body["quota_attached"] == 4
    assert body["quota_missing"] == 1
    assert body.get("project_id")
    if mtime is not None:
        assert GLD.stat().st_mtime == mtime


def test_import_rejects_unknown_system(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    r = client.post("/api/v1/import", json={
        "path": SAMPLE_2013,
        "system_id": "jx-mixed",
    })
    assert r.status_code == 400, r.text


def test_workbench_lists_bills_and_existing_quotas(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    r = client.post("/api/v1/import", json={
        "path": SAMPLE_2013,
        "system_id": "jx-2013-2004",
    })
    assert r.status_code == 200, r.text
    pid = r.json()["project_id"]
    g = client.get("/api/v1/projects/%s/bills" % pid)
    assert g.status_code == 200, g.text
    body = g.json()
    bills = body["bills"]
    assert len(bills) == 5
    by_code = {b["code"]: b for b in bills}
    for bill in bills:
        assert {"code", "name", "unit", "qty", "quotas"} <= set(bill)
        assert "组价结果" not in bill
        assert "priced_amount" not in bill
    bolt = by_code["010516001001"]
    assert bolt["name"] == "螺栓"
    assert bolt["unit"] == "t"
    assert bolt["qty"] == "32"
    assert bolt["quotas"] == []
    assert bolt["quota_status"] == "缺套法"
    pipe = by_code["011503001001"]
    assert any(q["no"] == "B1-204" for q in pipe["quotas"])
    assert all("qty" in q and "no" in q for q in pipe["quotas"])
    if "source_amount" in bolt:
        assert "source" in "source_amount"
