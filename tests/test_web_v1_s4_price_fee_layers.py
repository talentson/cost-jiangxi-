# -*- coding: utf-8 -*-
"""S4-04 编制台：组价结果区只读展示费用分层与拒价、待核实披露。"""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from tools.web.app import app

BASE = Path(__file__).resolve().parent.parent
INDEX = BASE / "tools" / "web" / "static" / "index.html"

SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"
SYS13 = "jx-2013-2004"


def _html() -> str:
    assert INDEX.is_file(), "前端静态页缺失：%s" % INDEX
    return INDEX.read_text(encoding="utf-8")


def _func_src(name: str) -> str:
    html = _html()
    m = re.search(r"(?:async )?function %s\(([^)]*)\)\{(.*?)\n\}" % re.escape(name),
                  html, re.S)
    assert m, "找不到 %s 函数" % name
    return "function %s(%s){%s\n}" % (name, m.group(1), m.group(2))


def _client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(tmp_path / "v1_projects"))
    return TestClient(app)


def test_render_v1_price_shows_fee_layers_and_status_basis():
    src = _func_src("renderV1Price")
    assert "r.fee" in src, "renderV1Price 必须读取接口字段 fee"
    assert "r.status_basis" in src, "renderV1Price 必须读取接口字段 status_basis"
    assert 'id="v1-fee"' in src, "费用分层应有稳定挂点 #v1-fee"
    assert 'id="v1-status-basis"' in src, "可用依据应有稳定挂点 #v1-status-basis"
    for key in (".A", ".labor", ".material", ".machine"):
        assert key in src, "费用分层未读取 fee%s" % key
    for label in ("A ", "人工", "材料", "机械"):
        assert label in src, "费用分层缺少文案：%s" % label
    assert "不含拒价" in src or "不进总价" in src
    # 总价仍走既有门禁：不出数只改金额行，不在页面另造总价
    assert "r.total==null" in src or "r.total == null" in src
    assert "本次不出总价" in src
    assert "total_status" in src


def test_render_v1_price_shows_rejected_and_unverified_with_reasons():
    src = _func_src("renderV1Price")
    assert "r.official_rejected" in src, "必须展示 official_rejected，不许静默丢弃"
    assert "r.official_unverified" in src, "必须展示 official_unverified，不许静默丢弃"
    assert 'id="v1-official-rejected"' in src
    assert 'id="v1-official-unverified"' in src
    assert "名称不符·待核实" in src, "拒价行缺省文案应为「名称不符·待核实」"
    assert "待核实" in src
    assert "不进总价" in src, "拒价须标明不进总价"
    assert ".reason" in src, "拒价行应展示接口给出的 reason"
    assert ".note" in src, "待核实行应展示接口给出的 note"
    assert "warnbox" in src


def test_fee_layers_still_render_when_total_is_null():
    """不出总价时，只要接口有值，费用分层与拒价披露仍应可见。"""
    src = _func_src("renderV1Price")
    i_inner = src.find("out.innerHTML")
    assert i_inner >= 0, "找不到 out.innerHTML"
    template = src[i_inner:]
    for needle in ("${feeBlock}", "${basisBlock}", "${rejectedBlock}", "${unverifiedBlock}"):
        assert needle in template, (
            "组价结果模板在不出总价时也必须写入 %s，不得只挂在有总价的分支" % needle
        )
    # 金额三元式只负责 #v1-amount，不得把费用分层包进去
    m = re.search(
        r"const amount = \(r\.total\s*==\s*null\)\s*\?([\s\S]*?);\s*//",
        src,
    )
    if not m:
        m = re.search(r"const amount = \(r\.total\s*==\s*null\)\s*\?([\s\S]*?);", src)
    assert m, "找不到金额行三元式"
    amount_expr = m.group(1)
    assert 'id="v1-amount"' in amount_expr
    for banned in ("v1-fee", "v1-status-basis", "v1-official-rejected", "v1-official-unverified"):
        assert banned not in amount_expr, (
            "费用分层/拒价不得塞进金额三元式，否则不出总价时会被一起换掉：%s" % banned
        )


def test_render_v1_price_is_readonly_and_does_not_auto_price():
    src = _func_src("renderV1Price")
    assert "v1Price(" not in src, "组价结果渲染不得自动调用 v1Price("
    assert "/price" not in src or "v1-price-out" in src
    assert "v1Price(" not in src
    low = src.lower()
    assert "ocr" not in low, "不得把 OCR 试算接到组价结果区"
    assert "试算" not in src
    assert "source_amount" not in src
    assert "source_quotas" not in src
    assert "source_composition" not in src
    # 不得把源表构成写入 fee，也不得把对照口径或拒价加进总价
    assert not re.search(r"r\.fee\s*=", src), "页面不得改写接口 fee"
    assert not re.search(r"r\.total\s*\+", src), "页面不得把拒价或其他口径加进总价"
    assert "不相加" in src


def test_priced_sample_api_already_returns_fee_layers(tmp_path, monkeypatch):
    """组价接口已返回 A / 三费与披露字段；页面只读展示，不新开后端。"""
    client = _client(tmp_path, monkeypatch)
    imported = client.post("/api/v1/import", json={"path": SAMPLE_2013, "system_id": SYS13})
    assert imported.status_code == 200, imported.text
    pid = imported.json()["project_id"]
    resp = client.post(
        "/api/v1/projects/%s/price" % pid,
        json={"system_id": SYS13, "profession": "建筑工程"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    fee = body["fee"]
    a = Decimal(str(fee["A"]))
    labor = Decimal(str(fee["labor"]))
    material = Decimal(str(fee["material"]))
    machine = Decimal(str(fee["machine"]))
    assert a > 0 and (labor > 0 or material > 0 or machine > 0), fee
    assert "status_basis" in body and body["status_basis"]
    assert "official_rejected" in body and "official_unverified" in body
    assert isinstance(body["official_rejected"], list)
    assert isinstance(body["official_unverified"], list)
