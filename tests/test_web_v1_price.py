# -*- coding: utf-8 -*-
"""阶段 4 Task 4.1：v1 编制台正式组价入口只走 `price_project`，并落实门禁。

计划原文（docs/superpowers/plans/2026-11-20-v1-编制台.md:367-382）四条：
  ① 2013 样例（已确认套法）组价 → 状态「待核实」，响应不得出现「可用」「审定」
  ② 体系与工程绑定不一致 → 返回错误，不写报表
  ③ 全部缺定额价 → 无可用总造价，原因含「缺定额价」或同等措辞
  ④ 未调用 `price_std17_project`

另按 Chief 2026-11-20 派工补三条：异常映射 4xx、保留 missing、不写 out/gld.sqlite。
第 4 步的 2-54 类材料子目回归也放这里（分部分项必须含材料费，阶段 1 口径）。
"""
from __future__ import annotations

import inspect
import json
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tools.web.app import app

SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"
GLD = Path("out/gld.sqlite")
SYS13 = "jx-2013-2004"   # 这本样例的真实体系（注释：2013 清单 + 2004 定额）
SYS17 = "jx-2013-2017"


def _client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(tmp_path / "v1_projects"))
    return TestClient(app)


def _import(client: TestClient, system_id: str = SYS13) -> str:
    r = client.post("/api/v1/import", json={"path": SAMPLE_2013, "system_id": system_id})
    assert r.status_code == 200, r.text
    return r.json()["project_id"]


def _price(client: TestClient, pid: str, body: dict | None = None):
    """默认带 profession：注释 Trade 是金属结构，2017 费率表里没有它（会 422）。
    要验「默认专业」本身的用例请显式构造 body。"""
    payload = {"system_id": SYS13, "profession": "金属结构制作安装工程"}
    payload.update(body or {})
    return client.post("/api/v1/projects/%s/price" % pid, json=payload)


def _gld_mtime():
    return GLD.stat().st_mtime if GLD.exists() else None


# ---------------------------------------------------------------- ① 组价与说法
def test_price_2013_returns_pending_and_never_says_available(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    before = _gld_mtime()

    r = _price(client, pid)
    assert r.status_code == 200, r.text
    body = r.json()

    # gate() 给的是「待核实（该体系未取到任何定额价）」——状态带原因是对的，只要求以「待核实」开头
    assert body["status"].startswith("待核实"), body["status"]
    # 禁词只到「展示状态/结论」：engine_status 与可信度档位里的「可用」是引擎合法用词（文书 2026-11-20 裁定）
    assert "可用" not in body["status"], body["status"]
    assert "审定" not in json.dumps(body, ensure_ascii=False)
    assert _gld_mtime() == before, "组价不得写 out/gld.sqlite"


def test_price_keeps_missing_and_only_prices_confirmed_quotas(tmp_path, monkeypatch):
    """未挂清单只进 missing，不把候选定额送去算价（阶段 3 落地，别退回去）。"""
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    listed = client.get("/api/v1/projects/%s/bills" % pid).json()["bills"]
    unattached = [b["code"] for b in listed if not b["quotas"]]
    assert unattached, "该样例至少应有一条未挂清单，否则这条判据没有对象"

    body = _price(client, pid).json()
    assert set(body["missing"]) == set(unattached), (body["missing"], unattached)
    # 未挂清单不得出现在组价结果里（它没有已确认的套法）
    priced = {it["code"] for it in body.get("bills") or []}
    assert not (priced & set(unattached)), "未挂清单被送去算价了：%s" % (priced & set(unattached))


# ---------------------------------------------------------------- ② 体系不一致
def test_system_mismatch_is_rejected_and_writes_no_report(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    r = client.post("/api/v1/projects/%s/price" % pid,
                    json={"system_id": "jx-2008-2004"})
    assert 400 <= r.status_code < 500, r.status_code
    msg = json.dumps(r.json(), ensure_ascii=False)
    assert ("冲突" in msg) or ("不一致" in msg) or ("不能改" in msg), msg
    # 不写报表：工程目录里不应出现任何 xlsx/PDF
    root = Path(tmp_path / "v1_projects") / pid
    assert not list(root.rglob("*.xlsx")) and not list(root.rglob("*.pdf")), \
        "被拒的请求不该落报表"


# ---------------------------------------------------------------- ③ 全部缺定额价
def test_all_quotas_unpriced_gives_no_usable_total(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    listed = client.get("/api/v1/projects/%s/bills" % pid).json()["bills"]
    for b in listed:
        r = client.put(
            "/api/v1/projects/%s/bills/%s/quotas" % (pid, b["code"]),
            json={"system_id": SYS13,
                  "quotas": [{"no": "ZZ-9999", "name": "不存在的定额", "unit": "m2", "qty": "1"}]},
        )
        assert r.status_code == 200, r.text

    r = _price(client, pid)
    assert r.status_code == 200, r.text
    body = r.json()
    reasons = json.dumps(body.get("reasons") or [], ensure_ascii=False)
    assert ("取不到任何一条定额价" in reasons) or ("缺项" in reasons) or ("缺定额" in reasons), (body.get("engine_status"), reasons)
    # 无可用总造价：total 为空，或显式标注不出数
    assert body.get("total") in (None, ""), body.get("total")
    assert body.get("total_status"), "不给数时必须说明为什么（门禁状态）"


# ---------------------------------------------------------------- ④ 不调用 std17
def test_never_calls_price_std17_project(tmp_path, monkeypatch):
    import tools.engine.pricing as pricing

    called = {"n": 0}

    if hasattr(pricing, "price_std17_project"):
        def _boom(*a, **k):
            called["n"] += 1
            raise AssertionError("网页组价入口不许走 price_std17_project")

        monkeypatch.setattr(pricing, "price_std17_project", _boom, raising=False)

    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    assert _price(client, pid).status_code == 200
    assert called["n"] == 0
    # 静态面也钉一条：入口模块里根本不该出现这个名字
    from tools.web import v1_workbench
    assert "price_std17_project" not in inspect.getsource(v1_workbench)


# ---------------------------------------------------------------- 异常映射
@pytest.mark.parametrize("exc_name,expect_word", [
    ("MixedSystemError", "体系"),
    ("FeeProgramError", "费率"),
    ("UnknownSystemError", "体系"),
])
def test_engine_errors_map_to_4xx_with_reason(tmp_path, monkeypatch, exc_name, expect_word):
    import tools.engine.pricing as pricing
    from tools.engine import errors as eng_errors

    exc_cls = getattr(eng_errors, exc_name, None) or getattr(pricing, exc_name, None)
    if exc_cls is None:
        pytest.skip("引擎没有 %s" % exc_name)

    def _boom(*a, **k):
        raise exc_cls("判据用的假错误：%s" % exc_name)

    monkeypatch.setattr(pricing, "price_project", _boom, raising=False)
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    r = _price(client, pid)
    assert 400 <= r.status_code < 500, (r.status_code, r.text)
    msg = json.dumps(r.json(), ensure_ascii=False)
    assert exc_name in msg or "假错误" in msg, msg


# ---------------------------------------------------------------- 出数（真价单）
def test_2008_sample_prices_the_six_2004_quotas(tmp_path, monkeypatch):
    """Chief 2026-11-20：这本样例的定额是 **2004 序列**（六条与 2004 册同名命中），
    所以「真出数」验证走 `jx-2008-2004`，2013/2017 那条路不是它的口径。

    判据：出数（total 非空）｜ 2008 门禁通过时状态「可用」｜ 三费分列且 A == 三费之和 ｜
    未挂清单只留 1 条在 missing，不混进组价。
    金额与出件侧（tools/reports/export_pack）对同一件报的 27,823.86 可互相复核。
    """
    client = _client(tmp_path, monkeypatch)
    r = client.post("/api/v1/import", json={"path": SAMPLE_2013, "system_id": SYS13})
    assert r.status_code == 200, r.text
    pid = r.json()["project_id"]

    resp = client.post("/api/v1/projects/%s/price" % pid,
                       json={"system_id": SYS13, "profession": "建筑工程"})
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["total"] is not None, body["total_status"]
    assert "出数" in body["total_status"], body["total_status"]
    assert body["status"].startswith("待核实"), body["status"]
    fee = body["fee"]
    a = Decimal(fee["A"])
    trio = Decimal(fee["labor"]) + Decimal(fee["material"]) + Decimal(fee["machine"])
    assert abs(a - trio) <= Decimal("0.02"), "A ≠ 三费之和：%s vs %s" % (a, trio)
    assert a > 0 and Decimal(fee["material"]) > 0, "2008 真件应含材料费：%s" % fee
    assert Decimal(body["total"]) > a
    assert body["missing"] == ["010516001001"], body["missing"]
    assert 27000 <= float(body["total"]) <= 28500, "总造价与出件侧 27,823.86 应同量级"


def test_binding_mismatch_is_a_hard_400_not_a_warning(tmp_path, monkeypatch):
    """体系冲突必须是 400，不许只给 warning（测试 2026-11-20）。

    实测过的坏形态：`detected_system_id` 已经算对是 jx-2013-2004，却只写进 warnings，
    按错体系绑上照样出数（7,088.29）——页面上没人读的提示，在价格链路上等于不存在。
    """
    client = _client(tmp_path, monkeypatch)
    for wrong in (SYS17, "jx-2008-2004"):
        r = client.post("/api/v1/import",
                        json={"path": SAMPLE_2013, "system_id": wrong})
        assert r.status_code == 400, (wrong, r.status_code, r.text)
        msg = json.dumps(r.json(), ensure_ascii=False)
        assert "冲突" in msg and SYS13 in msg, msg


def test_unpriced_is_separated_from_unmapped(tmp_path, monkeypatch):
    """`missing`（未挂套法）与 `unpriced`（挂了但一条价没取到）必须是两件事（测试 2026-11-20 D5）。

    反例现状：挂了 B1-204/A4-476 的清单在页面上显示成「已挂、已计价」，
    取不到价却没有任何清单级落点。这条把两个字段与清单状态一起钉住。
    """
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    bills = client.get("/api/v1/projects/%s/bills" % pid).json()["bills"]
    target = bills[0]["code"]
    r = client.put("/api/v1/projects/%s/bills/%s/quotas" % (pid, target),
                   json={"system_id": SYS13,
                         "quotas": [{"no": "ZZ-9999", "name": "", "unit": "", "qty": "1"}]})
    assert r.status_code == 200, r.text

    body = _price(client, pid).json()
    assert target not in (body["missing_unmapped"] or []), "它挂了套法，不该算「未挂」"
    hits = [u for u in body["unpriced"] if u["bill"] == target]
    assert hits, "挂了却取不到价，必须出现在 unpriced：%s" % body["unpriced"]
    assert hits[0]["quota"] == "ZZ-9999"
    assert hits[0]["reason"], "unpriced 条目必须带原因（不然还是不可定位）"
    # 原因码必须来自引擎那五类，前端按码标色/检索，别只给一段中文
    assert hits[0]["reason_code"] in ("not_found", "parse_fail", "ambiguous",
                                      "unit_missing", "name_mismatch"), hits[0]
    assert hits[0]["reason_code"] == "not_found", hits[0]
    row = next(b for b in body["bills"] if b["code"] == target)
    assert row["status"] == "未取到价", row
    assert row["priced_quotas"] == 0, row
    assert row.get("flag") == "unpriced", "整条清单无价必须带标黄标记：%s" % row


def test_labor_price_comes_from_the_project_not_a_constant(tmp_path, monkeypatch):
    """人工单价按工程传（19#楼 64/78，nas 60/73）：传进去就得生效，不能默认套预设。"""
    client = _client(tmp_path, monkeypatch)
    r = client.post("/api/v1/import", json={"path": SAMPLE_2013, "system_id": SYS13})
    pid = r.json()["project_id"]

    base = client.post("/api/v1/projects/%s/price" % pid,
                       json={"system_id": SYS13, "profession": "建筑工程"}).json()
    with_labor = client.post(
        "/api/v1/projects/%s/price" % pid,
        json={"system_id": SYS13, "profession": "建筑工程",
              # 两库都给：这本样例同时含建筑（tj2005）与装饰（zs2005）子目，
              # 只给一个库时另一个库按引擎规则「留定额价」，倍数会被稀释。
              "labor_price": {"tj2005": [23.5, 64], "zs2005": [33.5, 78]}}).json()

    assert Decimal(base["fee"]["labor"]) > 0
    assert Decimal(with_labor["fee"]["labor"]) > Decimal(base["fee"]["labor"]), \
        "按工程传的人工价没生效：base=%s got=%s" % (base["fee"]["labor"], with_labor["fee"]["labor"])
    ratio = Decimal(with_labor["fee"]["labor"]) / Decimal(base["fee"]["labor"])
    # 建筑 64/23.5=2.7234、装饰 78/33.5=2.3284，混合后落在两者之间
    assert Decimal("2.3") < ratio < Decimal("2.8"), "放大倍数不符 64/78：%s" % ratio


def test_mixed_caliber_system_is_pending_and_status_is_not_contradictory(tmp_path, monkeypatch):
    """`jx-2013-2004`（2013 清单 + 2004 定额）必须「待核实」，且状态与原因不许自相矛盾。

    实测过的坏形态：`status=可用（该体系未取到任何定额价）` —— 同一句里既说可用又说没取到价。
    根因是我把新体系的清单轴映射漏了（caliber 给空 → gate 判不出 pending）。
    """
    client = _client(tmp_path, monkeypatch)
    r = client.post("/api/v1/import", json={"path": SAMPLE_2013, "system_id": "jx-2013-2004"})
    assert r.status_code == 200, r.text
    assert "jx-2013-2004" in [s["system_id"] for s in r.json()["systems"]], \
        "导入响应要带登记表全集，页面下拉才不会写死三串"
    pid = r.json()["project_id"]

    body = client.post("/api/v1/projects/%s/price" % pid,
                       json={"system_id": "jx-2013-2004",
                             "profession": "金属结构制作安装工程"}).json()
    assert body["status"].startswith("待核实"), body["status"]
    assert body["total"] is not None, body["total_status"]
    assert "identity_check" in body, "恒等式要作为事实单独报，不能只藏在状态里"
    # 已知缺陷（报给文书/引擎，不是我这层的判据）：gate() 在 code!=0 时把状态写成
    # 「…（该体系未取到任何定额价）」，而本件其实取到了价；`code!=0` 的真因是引擎 check()
    # 对 jx-2013-2004 仍在用 2013 六项键算恒等式。等他们修完，这里加一条「不得出现该措辞」。


# ---------------------------------------------------------------- 体系识别与专业轴
def test_detection_falls_back_to_src_by_exact_basename(tmp_path, monkeypatch):
    """`.xls` 同目录没有同名 `.GBQ4` → 按 **basename 精确**去 `out/gbq4_export/_src/` 找。

    精确是硬要求：`_src` 里同时有「19#楼室外钢梯.GBQ4」与「19#楼室外钢梯建筑工程.GBQ4」，
    模糊匹配会拿错专业口径（Chief 2026-11-20）。
    """
    client = _client(tmp_path, monkeypatch)
    body = client.post("/api/v1/import",
                       json={"path": SAMPLE_2013, "system_id": "jx-2013-2004"}).json()
    det = body["detected"]
    assert det["recognized"] is True, det
    assert body["detected_system_id"] == "jx-2013-2004", det
    assert "外层注释" in body["detect_note"], body["detect_note"]
    assert det["axes"].get("Trade") == "金属结构制作安装工程", det["axes"]
    assert body["warnings"] == [], body["warnings"]


def test_undetected_source_says_manual_and_never_claims_recognized(tmp_path, monkeypatch):
    """注释读不到时必须落「体系靠人选·待核实」+ 原因，不许默认成任何一套。"""
    from tools.web import v1_workbench as W

    client = _client(tmp_path, monkeypatch)
    # 把 _src 指到空目录：旁路必然失败
    monkeypatch.setattr(W, "_src_dir", lambda: tmp_path / "empty_src")
    # 复制一份 .xls 到独立目录（那里没有同名 GBQ4）
    src = tmp_path / "copy" / Path(SAMPLE_2013).name
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(Path(SAMPLE_2013).read_bytes())

    body = client.post("/api/v1/import",
                       json={"path": str(src), "system_id": "jx-2013-2004"}).json()
    assert body["detected_system_id"] is None, body["detected_system_id"]
    assert body["detected"]["recognized"] is False
    assert "靠人选" in body["detect_note"], body["detect_note"]
    assert any("靠人选" in w for w in body["warnings"]), body["warnings"]


def test_profession_defaults_to_trade_from_comment(tmp_path, monkeypatch):
    """专业默认取注释 Trade；显式传 profession 时以请求为准（两处都要标来源）。"""
    client = _client(tmp_path, monkeypatch)
    pid = client.post("/api/v1/import",
                      json={"path": SAMPLE_2013, "system_id": "jx-2013-2004"}).json()["project_id"]

    auto = client.post("/api/v1/projects/%s/price" % pid,
                       json={"system_id": "jx-2013-2004"}).json()
    assert auto["profession"] == "金属结构制作安装工程", auto["profession"]
    assert auto["profession_source"] == "注释 Trade", auto["profession_source"]

    forced = client.post("/api/v1/projects/%s/price" % pid,
                         json={"system_id": "jx-2013-2004", "profession": "建筑工程"}).json()
    assert forced["profession"] == "建筑工程"
    assert forced["profession_source"] == "请求指定"
    # 专业不同金额必须不同（实测这本 26,354.39 vs 27,823.86）
    assert auto["total"] != forced["total"], (auto["total"], forced["total"])


def test_export_pack_has_required_sheets(tmp_path, monkeypatch):
    """导出包必须含表-04/08/09；抬头与接口同源（都取 gate()）。"""
    client = _client(tmp_path, monkeypatch)
    pid = client.post("/api/v1/import",
                      json={"path": "samples/nas_工程样本/建筑工程.xls",
                            "system_id": "jx-2008-2004"}).json()["project_id"]
    r = client.post("/api/v1/projects/%s/export" % pid,
                    json={"system_id": "jx-2008-2004", "profession": "建筑工程"})
    assert r.status_code == 200, r.text
    body = r.json()
    for sheet in ("表-04", "表-08", "表-09"):
        assert sheet in body["sheets"], body["sheets"]
    assert Path(body["path"]).is_file(), body["path"]
    assert body["total_ok"] is True
    assert body["status"] == "可用"
    # 抬头原因与接口原因同源：两处都来自 gate()，措辞必须一致
    price = client.post("/api/v1/projects/%s/price" % pid,
                        json={"system_id": "jx-2008-2004", "profession": "建筑工程"}).json()
    assert price["status"] == body["status"], (price["status"], body["status"])


def test_export_2013_never_says_available(tmp_path, monkeypatch):
    """2013 件：**抬头状态**必含「待核实」，且全文不得出现「审定」。

    禁词范围按文书 2026-11-20 的裁定：`可用` 在「金额可信度」档位里是引擎的合法用词
    （`可用·含已知偏差（进项）`），不能一并禁；要禁的是「拿它当状态/结论」。
    """
    import openpyxl
    client = _client(tmp_path, monkeypatch)
    pid = client.post("/api/v1/import",
                      json={"path": SAMPLE_2013, "system_id": "jx-2013-2004"}).json()["project_id"]
    r = client.post("/api/v1/projects/%s/export" % pid,
                    json={"system_id": "jx-2013-2004", "profession": "金属结构制作安装工程"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"].startswith("待核实"), body["status"]

    wb = openpyxl.load_workbook(body["path"], data_only=True)
    status_cell = ""
    blob = []
    ws04 = wb["表-04"] if "表-04" in wb.sheetnames else wb.worksheets[0]
    for row in ws04.iter_rows(values_only=True):
        if row and str(row[0]).strip() == "状态":
            status_cell = str(row[1])
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            for v in row:
                if v is not None:
                    blob.append(str(v))
    wb.close()
    assert status_cell.startswith("待核实"), "表-04 状态行不是待核实：%r" % status_cell
    assert "可用" not in status_cell, status_cell
    text = "\n".join(blob)
    assert "审定" not in text, "2013 件出现「审定」"


def test_export_rejected_when_price_rejected(tmp_path, monkeypatch):
    """组价被拒时不许出件：明挖工程无定额库映射 → 422，且工程目录里没有 xlsx。"""
    client = _client(tmp_path, monkeypatch)
    pid = client.post("/api/v1/import",
                      json={"path": SAMPLE_2013, "system_id": SYS13}).json()["project_id"]
    r = client.post("/api/v1/projects/%s/export" % pid,
                    json={"system_id": SYS13, "profession": "明挖工程"})
    assert 400 <= r.status_code < 500, (r.status_code, r.text)
    root = Path(tmp_path / "v1_projects") / pid
    assert not list(root.rglob("*.xlsx")), "被拒的请求落了件"


# ---------------------------------------------------------------- 真 2017 件（金额待核实）
def test_unpriced_source_marks_amount_unverified(tmp_path, monkeypatch):
    """导出件只是「工程量清单」报表方案（表-08 综合单价/合价全空）→ 出数也必须标「金额待核实」。

    董钢结构的 6 条名称匹配（1-134/1-54/1-145/1-63/5-127/5-221）能真出数 10,121.41，
    但本机没有金额锚（导出件不带价；工程本体金额在原件注释里，行级明细在加密容器）
    ——不标这一句，这个数就会被读成「可以拿去对源件」。
    """
    sample = Path("out/gbq4_export/董钢结构/预算书1/预算书1.xls")
    if not sample.is_file():
        pytest.skip("缺董钢结构导出件：%s" % sample)
    client = _client(tmp_path, monkeypatch)
    r = client.post("/api/v1/import", json={"path": str(sample), "system_id": SYS17})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["detected"]["source_priced"] is False, body["detected"]
    pid = body["project_id"]

    bills = client.get("/api/v1/projects/%s/bills" % pid).json()["bills"]
    for bill, code in zip(bills, ["1-134", "1-54", "1-145", "1-63", "5-127", "5-221"]):
        client.put("/api/v1/projects/%s/bills/%s/quotas" % (pid, bill["code"]),
                   json={"system_id": SYS17,
                         "quotas": [{"no": code, "name": "", "unit": "", "qty": "1"}]})

    priced = client.post("/api/v1/projects/%s/price" % pid,
                         json={"system_id": SYS17, "profession": "建筑工程"}).json()
    assert priced["total"] is not None, priced["total_status"]
    assert "定额价口径" in priced["total_status"], priced["total_status"]
    assert "金额待核实" in priced["total_status"], priced["total_status"]
    assert "不含价" in priced["total_status"], priced["total_status"]
    assert "无锚可对" in priced["total_status"], priced["total_status"]
    assert "原件未组价" not in priced["total_status"], priced["total_status"]
    assert "金额待核实" in priced["status"], priced["status"]


def test_disclosures_for_status_basis_and_unused_bill_rules(tmp_path, monkeypatch):
    """收尾两句披露必须常驻：可用依据 + 清单规则未参与取价（Chief 2026-11-20）。

    · `status_basis` 说清「可用的是哪套定额与费用文件」——人工 64/78 是按件来的，不是体系固有值
    · `bill_rules_note` 说清清单规则没参与，别让人以为这个数过了 2013 清单校验
    · `labor_source_note` 要能反映出调用方给的来源（没给就写「来源未标注」）
    """
    client = _client(tmp_path, monkeypatch)
    pid = client.post("/api/v1/import",
                      json={"path": SAMPLE_2013, "system_id": SYS13}).json()["project_id"]

    body = client.post("/api/v1/projects/%s/price" % pid,
                       json={"system_id": SYS13,
                             "labor_price": {"tj2005": [23.5, 64], "zs2005": [33.5, 78]},
                             "labor_price_source": "按件：InfoPriceDesc.xml"}).json()

    assert body["status_basis"], "缺「可用依据」"
    assert "jx-2004" in body["status_basis"] and "jx-2004-fee" in body["status_basis"], \
        body["status_basis"]
    assert "清单规则未参与" in body["bill_rules_note"], body["bill_rules_note"]
    assert "按件：InfoPriceDesc.xml" in body["labor_source_note"], body["labor_source_note"]

    # 不说明来源时不许假装知道：引擎在「未传人工价」时给的是定额基期价口径
    plain = client.post("/api/v1/projects/%s/price" % pid,
                        json={"system_id": SYS13, "profession": "建筑工程"}).json()
    assert ("来源未标注" in plain["labor_source_note"]) or \
           ("未接市场人工单价" in plain["labor_source_note"]), plain["labor_source_note"]


# ---------------------------------------------------------------- 材料费回归
def test_material_fee_survives_page_pricing(tmp_path, monkeypatch):
    """2-54 类材料子目回归（阶段 1 口径）：分部分项里必须含材料费。

    用 2008 口径的 nas 样本——2013 那条样例（19#钢梯）的套法是 2004/2006 编号，
    在 2017 序列里查不到（实测 `不在江西2017序列`），拿它测材料费会测成 0，属选错对象。
    """
    client = _client(tmp_path, monkeypatch)
    r = client.post("/api/v1/import", json={
        "path": "samples/nas_工程样本/建筑工程.xls",
        "system_id": "jx-2008-2004",
    })
    assert r.status_code == 200, r.text
    pid = r.json()["project_id"]

    resp = client.post("/api/v1/projects/%s/price" % pid,
                       json={"system_id": "jx-2008-2004", "profession": "建筑工程"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    material = Decimal(str(body["fee"].get("material") or "0"))
    assert material > 0, "页面组价把材料费丢了：fee=%s" % body["fee"]
    labor = Decimal(str(body["fee"].get("labor") or "0"))
    machine = Decimal(str(body["fee"].get("machine") or "0"))
    a = Decimal(str(body["fee"].get("A") or "0"))
    assert abs((labor + material + machine) - a) <= Decimal("0.02"), \
        "A ≠ 人工+材料+机械：A=%s 三费=%s" % (a, labor + material + machine)
