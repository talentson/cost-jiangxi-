# -*- coding: utf-8 -*-
"""编制台外壳已接入功能模块：导航/面板存在，/mod 接口可用。"""
import pytest
from fastapi.testclient import TestClient

from tools.web.app import app

c = TestClient(app)


def test_shell_has_module_nav_and_panes():
    html = c.get("/").text
    for kw in ("定额库推荐", "人材机汇总", "造价指标", "数据质量"):
        assert kw in html
    for pane in ("pane-modquota", "pane-modres", "pane-modind", "pane-modq"):
        assert pane in html


def test_mod_projects_endpoint():
    r = c.get("/mod/projects")
    assert r.status_code == 200
    assert isinstance(r.json().get("items"), list)


def test_mod_health_and_quality():
    h = c.get("/mod/health").json()
    assert h["production"] > 0 and 0 <= h["price_ratio"] <= 1
    q = c.get("/mod/quota-quality").json()
    assert q["total_ok"] > 0 and "books" in q


def test_mod_project_scoped_endpoints():
    items = c.get("/mod/projects").json()["items"]
    if not items:
        pytest.skip("无工程")
    pid = items[0]["id"]
    for ep in (f"/mod/{pid}/tree", f"/mod/{pid}/coverage", f"/mod/{pid}/resources",
               f"/mod/{pid}/other", f"/mod/{pid}/measure"):
        assert c.get(ep).status_code == 200, ep
    d = c.get(f"/mod/{pid}/indicators?area=100").json()
    assert "total" in d and "rows" in d


def test_v1_projects_visible_to_modules():
    items = c.get("/mod/projects").json()["items"]
    v1 = [x for x in items if x.get("store") == "v1"]
    if not v1:
        pytest.skip("无 v1 工程")
    pid = v1[0]["id"]
    t = c.get(f"/mod/{pid}/tree").json()
    assert t["store"] == "v1" and t["counts"]["bills"] >= 1
    ind = c.get(f"/mod/{pid}/indicators?area=100").json()
    assert ind["store"] == "v1" and "total" in ind
    res = c.get(f"/mod/{pid}/resources").json()
    assert res["store"] == "v1" and "items" in res
