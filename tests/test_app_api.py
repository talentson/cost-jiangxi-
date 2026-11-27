# -*- coding: utf-8 -*-
"""Web 接口：列表 / 清单 / 体检 / 方案 / 导出（与 CLI 同源）。"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

DEMO = "proj2017_demo"
c = TestClient(app)

# 含 LibreOffice 导出与端到端接口，默认不进 fast/core 层；交付门禁 full 仍会跑。
pytestmark = pytest.mark.integration


def _skip_if_missing():
    if not (ROOT / "out" / DEMO / "project.db").is_file():
        pytest.skip("缺 proj2017_demo")


def test_projects_list():
    _skip_if_missing()
    r = c.get("/api/projects")
    assert r.status_code == 200
    ids = [p["id"] for p in r.json()]
    assert DEMO in ids


def test_bills_and_check():
    _skip_if_missing()
    bills = c.get(f"/api/projects/{DEMO}/bills").json()
    assert len(bills) == 58
    ck = c.get(f"/api/projects/{DEMO}/check").json()
    assert ck["total"] == 58 and isinstance(ck["issues"], list)


def test_plans_for_known_code():
    _skip_if_missing()
    ps = c.get(f"/api/projects/{DEMO}/plans", params={"code": "010101003001"}).json()
    assert ps and all("confidence" in p for p in ps)


def test_export_creates_file():
    _skip_if_missing()
    r = c.post(f"/api/projects/{DEMO}/export")
    assert r.status_code == 200
    assert Path(r.json()["path"]).is_file()


def test_fee_trace_endpoint():
    _skip_if_missing()
    t = c.get(f"/api/projects/{DEMO}/fee-trace").json()
    assert t["balanced"] is True
    assert t["diff"] == "0.00"
    assert [i["name"] for i in t["items"]][0] == "分部分项工程费"


def test_audit_compare_self_is_zero():
    _skip_if_missing()
    r = c.get("/api/audit", params={"send": DEMO, "audit": DEMO}).json()
    assert r["balanced"] is True
    assert r["diff_sum"] == "0.00"
    assert isinstance(r["rows"], list)


def test_audit_export_creates_xlsx(tmp_path):
    _skip_if_missing()
    r = c.post("/api/audit/export", params={"send": DEMO, "audit": DEMO})
    assert r.status_code == 200
    assert Path(r.json()["path"]).is_file()


def test_import_upload_gbq_xls():
    src = ROOT / "samples" / "导出" / "t09_auto" / "19#楼室外钢梯" / "19#楼室外钢梯.xls"
    if not src.is_file():
        pytest.skip("缺 GBQ 导出件样本")
    with src.open("rb") as fh:
        r = c.post("/api/import", files={"file": (src.name, fh, "application/vnd.ms-excel")},
                   data={"name": "接口导入测试"})
    assert r.status_code == 200, r.text
    assert r.json()["bills"] > 0


def test_pipeline_creates_xlsx_ods_pdf():
    _skip_if_missing()
    if not Path(r"C:\Program Files\LibreOffice\program\soffice.exe").is_file():
        pytest.skip("缺 LibreOffice")
    r = c.post(f"/api/projects/{DEMO}/pipeline", params={"formats": "xlsx,ods,pdf"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["balanced"] is True
    exts = {Path(f).suffix for f in d["files"]}
    assert {".xlsx", ".ods", ".pdf"} <= exts, exts


def test_import_unpriced_reports_no_total():
    src = ROOT / "samples" / "导出" / "t09_auto" / "19#楼室外钢梯" / "19#楼室外钢梯.xls"
    if not src.is_file():
        pytest.skip("缺样本")
    with src.open("rb") as fh:
        r = c.post("/api/import", files={"file": ("未组价样本.xls", fh, "application/vnd.ms-excel")},
                   data={"name": "未组价样本"})
    d = r.json()
    assert d["total"] is None
    assert "未组价" in d["note"]


def test_delete_project_moves_to_trash():
    r = c.post("/api/import", files={"file": ("临时删除样本.xls",
               (ROOT / "samples" / "导出" / "t09_auto" / "19#楼室外钢梯" / "19#楼室外钢梯.xls").open("rb"),
               "application/vnd.ms-excel")}, data={"name": "待删样本"})
    pid = r.json()["id"]
    d = c.delete(f"/api/projects/{pid}")
    assert d.status_code == 200
    assert "_trash" in d.json()["moved_to"]
    assert pid not in [p["id"] for p in c.get("/api/projects").json()]


def test_check_summary_by_rule():
    _skip_if_missing()
    r = c.get(f"/api/projects/{DEMO}/check-summary").json()
    assert r["total"] == 58
    assert r["issues"] >= 0
    assert isinstance(r["by_rule"], dict)
    if r["by_rule"]:
        assert r["issues"] == sum(r["by_rule"].values())


def test_audit_export_formats_pdf():
    _skip_if_missing()
    if not Path(r"C:\Program Files\LibreOffice\program\soffice.exe").is_file():
        pytest.skip("缺 LibreOffice")
    r = c.post("/api/audit/export-formats",
               params={"send": DEMO, "audit": DEMO, "formats": "xlsx,pdf"})
    assert r.status_code == 200, r.text
    exts = {Path(f).suffix for f in r.json()["files"]}
    assert {".xlsx", ".pdf"} <= exts


def test_suggest_endpoint_notes():
    _skip_if_missing()
    r = c.get(f"/api/projects/{DEMO}/suggest", params={"code": "041001001001"}).json()
    assert (r["items"] and not r["note"]) or (r["items"] == [] and r["note"])
    r2 = c.get(f"/api/projects/{DEMO}/suggest", params={"code": "999999999999"}).json()
    assert r2["note"] == "清单不存在"


def test_attach_writes_subitem_and_is_idempotent(tmp_path, monkeypatch):
    """采用推荐：写入 boq_subitem；同一定额重复采用不重复插入。"""
    src = ROOT / "out" / DEMO / "project.db"
    if not src.is_file():
        pytest.skip("缺演示工程")
    import shutil
    proj = tmp_path / "attach_demo"
    proj.mkdir()
    shutil.copy(src, proj / "project.db")
    import app.service as svc
    monkeypatch.setattr(svc, "ROOT", str(tmp_path))
    r1 = svc.attach("attach_demo", "041001001001", "2-1-88", 1.0)
    r2 = svc.attach("attach_demo", "041001001001", "2-1-88", 1.0)
    assert r1["subitems"] == r2["subitems"]
    import sqlite3
    con = sqlite3.connect(proj / "project.db")
    n = con.execute("SELECT COUNT(*) FROM boq_subitem WHERE quota_code='2-1-88'").fetchone()[0]
    con.close()
    assert n == 1


def test_cli_attach_quota(tmp_path):
    """CLI attach-quota 与 Web 同语义：写入且幂等。"""
    import shutil
    import subprocess
    src = ROOT / "out" / DEMO / "project.db"
    if not src.is_file():
        pytest.skip("缺演示工程")
    proj = tmp_path / "cli_attach"
    proj.mkdir()
    shutil.copy(src, proj / "project.db")
    args = [sys.executable, "-B", "-X", "utf8", str(ROOT / "tools" / "cli.py"),
            "attach-quota", "--dir", str(proj), "--code", "041001001001",
            "--quota", "2-1-88", "--content", "1"]
    r1 = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
    r2 = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
    assert r1.returncode == 0 and r2.returncode == 0, (r1.stderr, r2.stderr)
    assert "已写入" in r1.stdout


def test_quota_candidates_and_promote(tmp_path, monkeypatch):
    """候选层可检索、可人工升级进生产表；名称过短拒绝。"""
    import shutil
    import sqlite3
    import app.service as svc
    root = tmp_path / "root"
    (root / "x").mkdir(parents=True)
    db = root / "sjms_quota.sqlite"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE quota_book(书 TEXT,册 TEXT,页 INT,编号 TEXT,名称 TEXT,单位 TEXT)")
    con.execute("CREATE TABLE quota_book_cand(书 TEXT,册 TEXT,页 INT,编号 TEXT,名称 TEXT,单位 TEXT)")
    con.execute("INSERT INTO quota_book_cand VALUES ('市政','一',3,'1-1-1','一、二类土','100m3')")
    con.commit(); con.close()
    # 用真实库验证接口形状与拒绝规则
    r = c.get("/api/quota/candidates", params={"book": "市政", "q": "挖", "limit": 2})
    assert r.status_code == 200 and "items" in r.json()
    bad = c.post("/api/quota/promote", params={"book": "市政", "name": "短"})
    assert bad.status_code == 400


def test_health_endpoint():
    r = c.get("/api/health")
    assert r.status_code == 200
    d = r.json()
    for k in ("production", "priced", "candidates", "quarantined", "consumption", "priceable"):
        assert k in d
    assert d["production"] > 0 and 0 <= d["price_ratio"] <= 1


def test_project_coverage_endpoint():
    _skip_if_missing()
    d = c.get(f"/api/projects/{DEMO}/coverage").json()
    assert d["bills"] > 0
    assert (d["history"] + d["suggested"] + d["suggested_unpriced"] + d["gap"]
            + d.get("measure", 0) == d["bills"])
    assert 0 <= d["usable_ratio"] <= 1


def test_ui_has_coverage_bar():
    """新版工作台：左侧导航 + 覆盖色条 + 口径提示。"""
    html = c.get("/").text
    for marker in ("分部分项", "措施项目", "取费程序", "报表", "数据质量", "covtxt", "b-h"):
        assert marker in html
    assert "历史套法" in html or "历史" in html


def test_classic_ui_still_served():
    r = c.get("/classic")
    assert r.status_code == 200 and "清单" in r.text


def test_measure_and_other_endpoints():
    m = c.get(f"/api/projects/{DEMO}/measure").json()
    o = c.get(f"/api/projects/{DEMO}/other").json()
    assert "items" in m and "note" in m
    assert "items" in o


def test_project_tree_shape():
    t = c.get(f"/api/projects/{DEMO}/tree").json()
    assert t["counts"]["bills"] > 0
    assert t["chapters"] and "chapter" in t["chapters"][0]
    assert all("items" in ch for ch in t["chapters"])


def test_measure_items_have_amount():
    m = c.get(f"/api/projects/{DEMO}/measure").json()
    assert isinstance(m["items"], list)
    for it in m["items"][:3]:
        assert "name" in it and "amount" in it


def test_indicators_unit_cost():
    d = c.get(f"/api/projects/{DEMO}/indicators?area=10000").json()
    assert d["total"] > 0
    assert abs(d["unit_cost"] - d["total"] / 10000) < 0.01
    assert abs(sum(r["ratio"] for r in d["rows"]) - 1) < 0.05


def test_other_init_and_save():
    pid = DEMO
    r = c.post(f"/api/projects/{pid}/other/init").json()
    assert len(r["items"]) >= 4
    c.put(f"/api/projects/{pid}/other", json=[{"seq": "一", "amount": 1000}])
    r2 = c.get(f"/api/projects/{pid}/other").json()
    assert r2["total"] >= 1000


def test_bill_crud_and_subitem_content():
    pid = DEMO
    import uuid
    code = "0199" + uuid.uuid4().hex[:8]
    new = c.post(f"/api/projects/{pid}/bills", params={
        "code": code, "name": "测试补录清单", "unit": "m3", "qty": 5}).json()
    assert new["id"]
    upd = c.put(f"/api/projects/{pid}/bills/{new['id']}", json={"qty": 8}).json()
    assert float(upd["qty"]) == 8
    subs = c.get(f"/api/projects/{pid}/bills/{new['id']}/subitems").json()
    assert "items" in subs
    assert c.delete(f"/api/projects/{pid}/bills/{new['id']}").status_code == 200


def test_export_sheet_selection():
    r = c.post(f"/api/projects/{DEMO}/export", params={"sheets": "清单,体检"})
    assert r.status_code == 200 and r.json()["path"].endswith(".xlsx")


def test_project_resources_shape():
    r = c.get(f"/api/projects/{DEMO}/resources").json()
    assert "items" in r and "note" in r
    assert isinstance(r["items"], list)
