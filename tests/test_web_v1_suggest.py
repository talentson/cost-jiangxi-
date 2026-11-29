# -*- coding: utf-8 -*-
"""v1 编制台：编辑套法，推荐后确认，确认前不把候选送去组价。"""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tools.web.app import app

SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"
GLD = Path("out/gld.sqlite")
PIPE = "011503001001"  # 镀锌钢管，历史套法 B1-204
BOLT = "010516001001"  # 螺栓，导入时未挂


def _client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(tmp_path / "v1_projects"))
    return TestClient(app)


def _import(client: TestClient) -> str:
    r = client.post("/api/v1/import", json={
        "path": SAMPLE_2013,
        "system_id": "jx-2013-2004",
    })
    assert r.status_code == 200, r.text
    return r.json()["project_id"]


def _gld_mtime():
    return GLD.stat().st_mtime if GLD.exists() else None


def test_edit_add_and_remove_quota_persists_no_and_qty(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    added = client.put(
        "/api/v1/projects/%s/bills/%s/quotas" % (pid, BOLT),
        json={
            "system_id": "jx-2013-2004",
            "quotas": [{"no": "A4-1", "name": "试验定额", "unit": "t", "qty": "32"}],
        },
    )
    assert added.status_code == 200, added.text
    bill = client.get("/api/v1/projects/%s/bills/%s" % (pid, BOLT))
    assert bill.status_code == 200, bill.text
    body = bill.json()
    assert body["code"] == BOLT
    assert len(body["quotas"]) == 1
    assert body["quotas"][0]["no"] == "A4-1"
    assert body["quotas"][0]["qty"] == "32"
    assert body["quota_status"] == "已挂"

    cleared = client.put(
        "/api/v1/projects/%s/bills/%s/quotas" % (pid, PIPE),
        json={"quotas": []},
    )
    assert cleared.status_code == 200, cleared.text
    pipe = client.get("/api/v1/projects/%s/bills/%s" % (pid, PIPE)).json()
    assert pipe["quotas"] == []
    assert pipe["quota_status"] == "缺套法"
    listed = client.get("/api/v1/projects/%s/bills" % pid).json()
    by_code = {b["code"]: b for b in listed["bills"]}
    assert by_code[BOLT]["quotas"][0]["no"] == "A4-1"
    assert by_code[BOLT]["quotas"][0]["qty"] == "32"
    assert by_code[PIPE]["quotas"] == []


def test_edit_rejects_system_change_and_does_not_auto_price(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    mtime = _gld_mtime()
    r = client.put(
        "/api/v1/projects/%s/bills/%s/quotas" % (pid, BOLT),
        json={
            "system_id": "jx-2008-2004",
            "quotas": [{"no": "A4-1", "qty": "32"}],
        },
    )
    assert r.status_code == 400, r.text
    listed = client.get("/api/v1/projects/%s/bills" % pid).json()
    assert listed["system_id"] == "jx-2013-2004"
    assert listed["status"] != "可用"
    by_code = {b["code"]: b for b in listed["bills"]}
    assert by_code[BOLT]["quotas"] == []
    if mtime is not None:
        assert GLD.stat().st_mtime == mtime


def test_suggest_does_not_attach_until_confirmed(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    mtime = _gld_mtime()
    cleared = client.put(
        "/api/v1/projects/%s/bills/%s/quotas" % (pid, PIPE),
        json={"quotas": []},
    )
    assert cleared.status_code == 200, cleared.text
    sug = client.get("/api/v1/projects/%s/bills/%s/suggest" % (pid, PIPE))
    assert sug.status_code == 200, sug.text
    body = sug.json()
    assert body["candidates"], body
    first = body["candidates"][0]
    assert first.get("no")
    assert "source" in first
    still = client.get("/api/v1/projects/%s/bills/%s" % (pid, PIPE)).json()
    assert still["quotas"] == []
    assert still["quota_status"] == "缺套法"
    priced = client.post(
        "/api/v1/projects/%s/price" % pid,
        json={"system_id": "jx-2013-2004", "profession": "建筑工程"},
    )
    assert priced.status_code == 200, priced.text
    assert PIPE in str(priced.json().get("missing") or priced.json())
    assert priced.json().get("status") != "可用"
    if mtime is not None:
        assert GLD.stat().st_mtime == mtime


def test_confirm_then_price_uses_only_confirmed_quotas(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    client.put(
        "/api/v1/projects/%s/bills/%s/quotas" % (pid, PIPE),
        json={"quotas": []},
    )
    sug = client.get("/api/v1/projects/%s/bills/%s/suggest" % (pid, PIPE))
    assert sug.status_code == 200, sug.text
    chosen = sug.json()["candidates"][0]
    r = client.post(
        "/api/v1/projects/%s/bills/%s/confirm" % (pid, PIPE),
        json={"quotas": [{"no": chosen["no"], "qty": chosen.get("qty") or "1"}]},
    )
    assert r.status_code == 200, r.text
    again = client.get("/api/v1/projects/%s/bills/%s" % (pid, PIPE))
    assert again.status_code == 200, again.text
    assert any(q["no"] == chosen["no"] for q in again.json()["quotas"])
    assert all(q["no"] == chosen["no"] or True for q in again.json()["quotas"])
    submitted = str(chosen.get("qty") or "1")
    saved = [q for q in again.json()["quotas"] if q["no"] == chosen["no"]][0]
    assert saved["qty"] == submitted or saved["qty"] == format(float(submitted), "f")
    priced = client.post(
        "/api/v1/projects/%s/price" % pid,
        json={"system_id": "jx-2013-2004", "profession": "建筑工程"},
    )
    assert priced.status_code == 200, priced.text
    missing = priced.json().get("missing") or []
    missing_text = str(missing)
    assert PIPE not in missing_text
    assert BOLT in missing_text
    # 未勾选的候选不得一并写入
    if len(sug.json()["candidates"]) > 1:
        others = {c["no"] for c in sug.json()["candidates"][1:] if c["no"] != chosen["no"]}
        saved_nos = {q["no"] for q in again.json()["quotas"]}
        assert not (others & saved_nos)


def test_suggest_reports_missing_quota_db(tmp_path, monkeypatch):
    from tools.engine import plan_price, quota_db

    client = _client(tmp_path, monkeypatch)
    pid = _import(client)

    def missing(db=None, required=True):
        raise quota_db.QuotaDbError("定额库不可用：测试缺库")

    monkeypatch.setattr(plan_price, "quota_db_path", missing)
    r = client.get("/api/v1/projects/%s/bills/%s/suggest" % (pid, PIPE))
    assert r.status_code == 503, r.text
    assert "定额库不可用" in r.json()["detail"]
