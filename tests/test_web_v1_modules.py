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


def _make_v1(tmp_path, monkeypatch):
    """在临时目录造一个 v1 工程，避免动真实工程。"""
    from app import v1_bridge
    root = tmp_path / "v1"
    proj = root / "tmp-proj"
    proj.mkdir(parents=True)
    data = {"project": {"name": "临时工程", "units": [{"name": "单位工程", "sections": [
        {"name": "土石方", "bills": [{"code": "040101001001", "name": "挖一般土方",
                                      "unit": "m3", "qty": "10", "amount": "100", "quotas": []}]}]}]}}
    (proj / "project.json").write_text(__import__("json").dumps(data, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(v1_bridge, "V1_ROOT", str(root))
    return "tmp-proj"


def test_v1_attach_writeback(tmp_path, monkeypatch):
    pid = _make_v1(tmp_path, monkeypatch)
    r = c.post(f"/mod/{pid}/attach", params={"code": "040101001001", "quota": "T-1",
                                             "name": "测试", "unit": "m3", "price": 10})
    assert r.status_code == 200 and r.json()["subitems"] == 1
    t = c.get(f"/mod/{pid}/tree").json()
    assert t["counts"]["subitems"] == 1
    # 覆盖同一编号不叠加
    c.post(f"/mod/{pid}/attach", params={"code": "040101001001", "quota": "T-1"})
    assert c.get(f"/mod/{pid}/tree").json()["counts"]["subitems"] == 1


def test_measure_includes_unit_measure_list():
    items = c.get("/mod/projects").json()["items"]
    if not items:
        pytest.skip("无工程")
    pid = next((x["id"] for x in items if x.get("store") == "db"), items[0]["id"])
    d = c.get(f"/mod/{pid}/measure").json()
    assert "items" in d and "unit_measure" in d
    assert isinstance(d["unit_measure"], list)


def test_library_search_by_name_without_project():
    d = c.get("/mod/search", params={"name": "挖一般土方"}).json()
    items = d["items"]
    assert items, "按名称检索应返回候选"
    assert any(i["base"] and i["base"] > 0 for i in items), "TopN 中应有可计价项"
    assert all("score" in i and "priceable" in i for i in items)


def test_shell_embeds_module_reco_hook():
    html = c.get("/").text
    assert "loadV1ModuleReco" in html and "v1-mod-reco" in html


def test_shell_has_manual_entry():
    html = c.get("/").text
    for kw in ("手工指定", "mh-quota", "mh-go"):
        assert kw in html


def test_manual_attach_creates_subitem(tmp_path, monkeypatch):
    pid = _make_v1(tmp_path, monkeypatch)
    r = c.post(f"/mod/{pid}/attach", params={"code": "040101001001", "quota": "手-001",
                                             "name": "书里补录", "unit": "m3", "price": 88})
    assert r.status_code == 200 and r.json()["subitems"] == 1


def test_measure_check_reports_diff_and_verdict():
    items = c.get("/mod/projects").json()["items"]
    if not items:
        pytest.skip("无工程")
    pid = next((x["id"] for x in items if x.get("store") == "db"), items[0]["id"])
    d = c.get(f"/mod/{pid}/measure-check").json()
    for k in ("total_measure", "unit_measure", "mine", "fee_measure", "diff", "verdict"):
        assert k in d
    assert isinstance(d["verdict"], str) and d["verdict"]


def test_ops_log_records_attach(tmp_path, monkeypatch):
    pid = _make_v1(tmp_path, monkeypatch)
    c.post(f"/mod/{pid}/attach", params={"code": "040101001001", "quota": "AUD-1",
                                         "name": "留痕", "price": 5})
    items = c.get("/mod/ops-log", params={"pid": pid, "limit": 10}).json()["items"]
    assert items and items[0]["quota"] == "AUD-1" and items[0]["action"] == "attach-v1"


def test_suggest_all_returns_candidates_for_missing_bills():
    items = c.get("/mod/projects").json()["items"]
    if not items:
        pytest.skip("无工程")
    pid = next((x["id"] for x in items if x.get("store") == "db"), items[0]["id"])
    d = c.get(f"/mod/{pid}/suggest-all", params={"limit": 5}).json()
    assert "items" in d and isinstance(d["items"], list)
    for it in d["items"]:
        assert "code" in it and "candidates" in it
    assert "mq-batch" in c.get("/").text


def test_undo_reverts_attach(tmp_path, monkeypatch):
    pid = _make_v1(tmp_path, monkeypatch)
    c.post(f"/mod/{pid}/attach", params={"code": "040101001001", "quota": "R-1"})
    log = c.get("/mod/ops-log", params={"pid": pid, "limit": 1}).json()["items"][0]
    r = c.post(f"/mod/ops-log/{log['id']}/undo")
    assert r.status_code == 200 and r.json()["ok"]
    assert c.get(f"/mod/{pid}/tree").json()["counts"]["subitems"] == 0
    # 再撤一次应 400（没有可撤的定额）
    assert c.post(f"/mod/ops-log/{log['id']}/undo").status_code in (400, 500)


def test_export_tender_endpoint():
    r = c.post("/mod/demo_project/export-tender", params={"file_no": "测〔2026〕009号"})
    if r.status_code == 400:
        pytest.skip("该工程不是清单库工程")
    assert r.status_code == 200
    d = r.json()
    assert d["path"].endswith(".xlsx") and "表-06" in d["sheets"]
    assert "btn-gen-tender" in c.get("/").text


def test_info_price_endpoints():
    iss = c.get("/mod/info/issues").json()
    if not iss.get("issues"):
        pytest.skip("未接入信息价库")
    assert iss["usable_rows"] > 1000
    d = c.get("/mod/info/search", params={"name": "水泥", "limit": 5}).json()
    assert d["items"] and d["cities"] and d["periods"]
    for it in d["items"]:
        assert it["price"] and it["period"] and it["city"]


def test_indicator_lib_ranges():
    d = c.get("/mod/indicator-lib", params={"limit": 10}).json()
    assert "items" in d and "note" in d
    assert "trimmed_samples" in d and "skipped_fixture" in d
    assert all(i["project"] is not None for i in d.get("by_project", [])[:3]) if d.get("by_project") else True
    for it in d["items"]:
        assert it["count"] >= 1 and it["min"] <= it["median"] <= it["max"]

    d2 = c.get("/mod/indicator-lib", params={"code": "010416001"}).json()
    assert all(i["code"].startswith("010416001") for i in d2["items"])


def test_shell_has_info_panes():
    html = c.get("/").text
    for kw in ("pane-modinfo", "pane-modindlib", "材料信息价", "造价指标库"):
        assert kw in html


def test_price_adjust_plan_logic():
    from tools.engine import price_adjust as pa
    demo = [{"name": "水泥", "unit": "t", "qty": 10, "price": 400},
            {"name": "不存在材料XYZ", "unit": "t", "qty": 1, "price": 1}]
    r = pa.plan(demo, city="景德镇")
    assert r["total"] == 2 and r["matched"] >= 1
    matched = [x for x in r["rows"] if x["note"] == "已匹配"]
    assert matched and matched[0]["new"] and matched[0]["diff"] is not None
    unmatched = [x for x in r["rows"] if x["note"] != "已匹配"]
    assert unmatched and unmatched[0]["new"] is None      # 未匹配不进合计
    assert r["delta_amount"] == round(sum(x["diff"] or 0 for x in matched), 2)


def test_price_adjust_endpoints():
    r = c.get("/mod/demo_project/price-adjust")
    if r.status_code != 200:
        pytest.skip("无工程库")
    d = r.json()
    assert "rows" in d and "matched" in d and "delta_amount" in d
    assert "mi-adj" in c.get("/").text


def test_price_adjust_apply_and_undo():
    body = [{"name": "水泥", "unit": "t", "qty": 10, "old": 400, "new": 420, "note": "已匹配"},
            {"name": "无价材料", "unit": "t", "qty": 1, "old": 1, "new": None, "note": "未匹配"}]
    r = c.post("/mod/demo_project/price-adjust/apply", json=body)
    d = r.json()
    assert d["applied"] == 1 and abs(d["delta_amount"] - 200) < 0.01     # 无价不落地
    log = c.get("/mod/demo_project/price-adjust/log").json()
    assert log["count"] >= 1
    first = log["items"][0]
    assert c.delete(f"/mod/demo_project/price-adjust/log/{first['id']}").status_code == 200


def test_shell_has_price_adjust_buttons():
    html = c.get("/").text
    for kw in ("mi-apply", "mi-log", "确认落地"):
        assert kw in html


def test_info_series_and_index():
    d = c.get("/mod/info/series", params={"name": "水泥", "spec": "32.5",
                                          "unit": "t", "city": "景德镇"}).json()
    items = d["items"]
    assert len(items) >= 3
    assert items[0]["index"] == 100.0                      # 首期指数 100
    assert all(i["index"] is not None for i in items)
    assert d["total_pct"] == round(items[-1]["index"] - 100, 2)


def test_info_movers_guards_extremes():
    d = c.get("/mod/info/movers", params={"city": "景德镇", "limit": 10}).json()
    assert "up" in d and "down" in d
    for row in d["up"] + d["down"]:
        assert -90 <= row["pct"] <= 100
        assert row["samples"] >= 6            # 样本门槛


def test_regs_index_and_search():
    d = c.get("/mod/regs/docs").json()
    items = [x for x in d["items"] if x["chunks"] > 0]
    assert items, "规范条文库应有可检索文档"
    r = c.get("/mod/regs/search", params={"q": "暂列", "limit": 5}).json()
    assert r["count"] >= 1
    for hit in r["items"]:
        assert hit["doc"] and hit["page"] is not None and hit["body"]


def test_shell_has_regs_pane():
    html = c.get("/").text
    for kw in ("pane-modregs", "规范条文", "rg-go"):
        assert kw in html


def test_timeshift_reference_prices():
    d = c.get("/mod/timeshift/search", params={"q": "挖掘机", "limit": 5}).json()
    assert d["count"] >= 1
    assert d["matched"] >= 1, "挖掘机应有可匹配的台班参考价"
    for it in d["items"]:
        if it.get("ref_price") is not None:
            assert it["ref_price"] > 0
            assert it["match"] >= 72
    assert "pane-modts" in c.get("/").text


def test_regs_for_quota_and_trend_export():
    d = c.get("/mod/regs/for-quota", params={"name": "安全文明施工费", "limit": 2}).json()
    assert "items" in d and "words" in d
    if d["items"]:
        assert d["items"][0]["doc"]
    r = c.post("/mod/info/trend.xlsx", params={"name": "水泥", "spec": "32.5",
                                               "unit": "t", "city": "景德镇"})
    assert r.status_code == 200 and r.json()["path"].endswith(".xlsx")


def test_tax_status_and_confirm_flow():
    st = c.get("/mod/demo_project/tax-status").json()
    assert "confirmed" in st and "note" in st
    r = c.post("/mod/demo_project/tax-confirm",
               params={"tax": "一般", "basis": "合同条款 3.2", "by": "测试"})
    assert r.status_code == 200 and r.json()["confirmed"]
    st2 = c.get("/mod/demo_project/tax-status").json()
    assert st2["confirmed"] and st2["tax"] == "一般"
    bad = c.post("/mod/demo_project/tax-confirm", params={"tax": "错误"})
    assert bad.status_code == 400
    assert "tax-general" in c.get("/").text


def test_cost_summary_includes_price_adjust():
    c.post("/mod/demo_project/price-adjust/apply",
           json=[{"name": "水泥", "unit": "t", "qty": 10, "old": 400, "new": 420}])
    d = c.get("/mod/demo_project/cost-summary").json()
    for k in ("bill", "measure", "other", "price_adjust", "subtotal_no_fee", "status"):
        assert k in d
    assert d["price_adjust"] > 0
    assert d["subtotal_no_fee"] >= d["price_adjust"]


def test_editions_endpoint_and_flag():
    d = c.get("/mod/demo_project/editions").json()
    assert "counts" in d and "note" in d
    assert d["total"] >= 1
    # 规模型工程（若含 2017 编码）必须给「仅总价参考」
    if d["counts"].get("2017") or d["counts"].get("2023"):
        assert "仅总价参考" in d["note"]


def test_ref_pair_flags_table_exists():
    import sqlite3
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    db = os.path.join(root, "out", "sjms_quota.sqlite")
    if not os.path.isfile(db):
        pytest.skip("缺库")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        n = con.execute("SELECT COUNT(*) FROM ref_pair_flags").fetchone()[0]
    finally:
        con.close()
    assert n >= 0            # 表存在即可（可能为 0 条）


def test_2017_fee_parsing_tables_and_report():
    import sqlite3
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    db = os.path.join(root, "out", "sjms_quota.sqlite")
    if not os.path.isfile(db):
        pytest.skip("缺库")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        n_ok = con.execute("SELECT COUNT(*) FROM quota_book_fee WHERE 状态='OK'").fetchone()[0]
        sample = con.execute(
            "SELECT 基价,人工费,材料费,机械费 FROM quota_book_fee WHERE 状态='OK' LIMIT 1").fetchone()
    finally:
        con.close()
    assert n_ok > 1000, "文本层直取应至少几千条通过自校验"
    base, lab, mat, mech = sample
    assert abs((lab + mat + mech) - base) <= 0.06      # 自校验口径
    h = c.get("/mod/health").json()
    q = h["quota2017"]
    assert q["fee_coverage"] > 0.2, "2017 人工费覆盖应显著高于原 6%"


def test_2017_full_table_and_health():
    import sqlite3
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    db = os.path.join(root, "out", "sjms_quota.sqlite")
    if not os.path.isfile(db):
        pytest.skip("缺库")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        n, lab = con.execute(
            "SELECT COUNT(*), SUM(CASE WHEN 人工费>0 THEN 1 ELSE 0 END) FROM quota_2017_full").fetchone()
        row = con.execute(
            "SELECT 基价,人工费,材料费,机械费 FROM quota_2017_full LIMIT 1").fetchone()
    finally:
        con.close()
    assert n and n > 10000
    assert lab == n, "全量条目应全部带人工费"
    assert abs((row[1] + row[2] + row[3]) - row[0]) <= 0.06
    q = c.get("/mod/health").json()["quota2017"]
    assert q["full_items"] >= 10000 and q["full_with_labor"] == q["full_items"]
    assert "full_name_ok" in q


def test_suggest_2017_returns_labor_and_mech():
    d = c.get("/mod/suggest-2017", params={"code": "030108001", "name": "风机", "k": 3}).json()
    items = d["items"]
    assert items, "2017 库应能检索到条目"
    for it in items[:3]:
        assert "base" in it and "labor" in it and "mech" in it
    assert any(it["labor"] > 0 for it in items)


def test_ocr_line_queue_status_and_backfill():
    import importlib.util
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location(
        "ocrline", os.path.join(root, "tools", "engine", "ocr_line.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    st = m.status()
    assert "tasks" in st and "pages_done" in st
    assert st["pages_done"] >= 1
    bf = m.backfill()                      # 幂等：重复跑不报错
    assert 0 <= bf["name_ratio"] <= 1
    assert 0 <= bf["unit_ratio"] <= 1
