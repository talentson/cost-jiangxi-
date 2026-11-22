# -*- coding: utf-8 -*-
"""T-20261122-005：网页导出路由必须把「对照口径」传进 build_pack。

收口 T-20261122-003 未完成项第 3 条：`POST /api/v1/projects/{id}/export` 原先走
`build_pack` 默认值，新件只有「另一套口径存在、不得互否」的通用披露，没有具体数字。
本单要求：
  ① 经该路由出的件，本件口径与「单条/按件口径」两套数的标签和数字同时出现在件内；
  ② 对照数按**本次组价结果**现算，不写死任何工程的数；19#楼样例对得上已公布锚
     （按清单量 A=19,928.70/总价=26,354.39；单条 A6-29 库内基价 A=5,246.48/总价=6,938.11；
     接人工 64/78 后 A=6,529.52/总价=8,634.87），且 5,246.48 与 8,634.87 不同行；
  ③ 未标口径必须被拒：请求显式给空口径/错口径 → 4xx；对照数给了数字却没标口径 → AssertionError。
"""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

import pytest

from tools.engine.pricing import PriceResult
from tools.reports.export_pack import (
    QTY_BASIS_LIST,
    QTY_BASIS_SINGLE,
    assert_caliber_labeled,
    caliber_rows,
)
from tools.web.app import app

SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"
SAMPLE_2008 = "samples/nas_工程样本/建筑工程.xls"
SYS13 = "jx-2013-2004"
SYS08 = "jx-2008-2004"
PROF13 = "金属结构制作安装工程"
# 19#楼按件人工（InfoPriceDesc.xml：建筑 23.5→64、装饰 33.5→78），按工程传，不当默认值。
LABOR_19 = {"tj2005": [23.5, 64], "zs2005": [33.5, 78]}


def _client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(tmp_path / "v1_projects"))
    return TestClient(app)


def _import(client: TestClient, path: str, system_id: str) -> str:
    r = client.post("/api/v1/import", json={"path": path, "system_id": system_id})
    assert r.status_code == 200, r.text
    return r.json()["project_id"]


def _export(client: TestClient, pid: str, system_id: str, profession: str, **extra):
    payload = {"system_id": system_id, "profession": profession}
    payload.update(extra)
    return client.post("/api/v1/projects/%s/export" % pid, json=payload)


def _note_rows(path: str) -> list[tuple[str, str]]:
    import openpyxl

    wb = openpyxl.load_workbook(path)
    ws = wb["出表说明"]
    rows = [(str(ws.cell(r, 1).value or ""), str(ws.cell(r, 2).value or ""))
            for r in range(1, ws.max_row + 1)]
    wb.close()
    return rows


def _all_rows(path: str):
    import openpyxl

    wb = openpyxl.load_workbook(path)
    for name in wb.sheetnames:
        yield name, [list(r) for r in wb[name].iter_rows(values_only=True)]
    wb.close()


def _alt_rows(path: str, quota_no: str) -> dict[str, str]:
    """出表说明里该定额号的对照组：{口径标签行键: 数值列}。"""
    return {k: v for k, v in _note_rows(path)
            if QTY_BASIS_SINGLE in k and quota_no in k}


def _plain(text: str) -> str:
    """去掉千分位，兼容出表说明原本的 str(Decimal) 写法与对照行的千分位写法。"""
    return text.replace(",", "")


# ------------------------------------------------------------------ ① 两套标签与数字
def test_export_route_carries_both_calibers_with_numbers(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client, SAMPLE_2013, SYS13)

    r = _export(client, pid, SYS13, PROF13)
    assert r.status_code == 200, r.text
    body = r.json()

    # 接口明说本件口径，且对照数由路由现算后传出（不是空数组）
    assert body["qty_basis"] == QTY_BASIS_LIST, body
    assert body["alt_calibers"], "导出路由没把对照口径传给 build_pack：%s" % body
    assert any("A6-29" in (a["label"] or "") for a in body["alt_calibers"]), body["alt_calibers"]

    path = body["path"]
    notes = dict(_note_rows(path))
    own = notes["本件总造价（%s）" % QTY_BASIS_LIST]
    assert "26354.39" in _plain(own) and "19928.70" in _plain(own), own

    # 已公布锚：单条 A6-29 库内基价 A=5,246.48、总价=6,938.11
    a629 = _alt_rows(path, "A6-29")
    assert a629, "件内没有 A6-29 的对照口径行：%s" % [k for k in notes]
    joined = "\n".join(a629.values())
    assert "5,246.48" in joined and "6,938.11" in joined, joined
    assert QTY_BASIS_SINGLE in "\n".join(a629.keys())

    # 整份件逐行机检：凡「总造价/总价 + 金额」的行都有口径标签
    for name, rows in _all_rows(path):
        for row in rows:
            assert_caliber_labeled([row], where=name)

    # 没接人工时不冒充接人工：不出现 8,634.87 这个接人工后的数
    assert "8,634.87" not in joined, joined


# ------------------------------------------------------------------ ② 锚不是同一对
def test_anchor_pairs_are_kept_apart_with_labor_price(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client, SAMPLE_2013, SYS13)

    r = _export(client, pid, SYS13, PROF13, labor_price=LABOR_19)
    assert r.status_code == 200, r.text
    path = r.json()["path"]

    a629 = _alt_rows(path, "A6-29")
    base_row = next((v for k, v in a629.items() if "库内基价" in k), "")
    labor_row = next((v for k, v in a629.items() if "接人工" in k), "")
    assert "5,246.48" in base_row and "6,938.11" in base_row, base_row
    assert "8,634.87" not in base_row, "5,246.48 与 8,634.87 被写成同一对：%s" % base_row
    assert "6,529.52" in labor_row and "8,634.87" in labor_row, labor_row
    assert "5,246.48" not in labor_row, "6,529.52 那行不该出现库内基价 A：%s" % labor_row

    # 本件（清单量口径）仍是自己的数，接人工后 31,290.13
    own = dict(_note_rows(path))["本件总造价（%s）" % QTY_BASIS_LIST]
    assert "31290.13" in _plain(own), own


# ------------------------------------------------------------------ ③ 未标口径必须被拒
def test_export_route_rejects_empty_or_wrong_qty_basis(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client, SAMPLE_2013, SYS13)

    for bad in ("", QTY_BASIS_SINGLE, "随便写一个口径"):
        r = _export(client, pid, SYS13, PROF13, qty_basis=bad)
        assert 400 <= r.status_code < 500, (bad, r.status_code, r.text)
        msg = json.dumps(r.json(), ensure_ascii=False)
        assert "口径" in msg, (bad, msg)

    # 只接受本路由真实采用的口径
    ok = _export(client, pid, SYS13, PROF13, qty_basis=QTY_BASIS_LIST)
    assert ok.status_code == 200, ok.text


def test_unlabeled_alt_numbers_are_rejected():
    """对照数给了数字却没标口径 → 出件层直接拒绝，不靠「对照口径N」序号蒙混。"""
    res = PriceResult(profession=PROF13, system_id=SYS13, total_key="M")
    res.fee = {"A": Decimal("19928.70"), "M": Decimal("26354.39")}
    g = {"total_ok": True}

    with pytest.raises(AssertionError):
        caliber_rows(res, g, alt_calibers=[{"A": "5,246.48", "total": "6,938.11"}])

    rows = caliber_rows(res, g, alt_calibers=[
        {"label": "%s·A6-29·库内基价" % QTY_BASIS_SINGLE,
         "A": "5,246.48", "total": "6,938.11"}])
    joined = "\n".join(" | ".join(str(v) for v in row) for row in rows)
    assert "5,246.48" in joined and QTY_BASIS_SINGLE in joined

    # 行级机检：未标口径的总价必须红
    with pytest.raises(AssertionError):
        assert_caliber_labeled([["总造价", "26,354.39"]], where="反例")


def test_export_gate_reads_disclosure_rows_beyond_row_20(tmp_path, monkeypatch):
    """对照口径一多，披露行会被推到第 20 行以后：门禁仍须读到「已取到价 6 条」。

    反例：只读前 20 行 → E3 报「未标」、E6 报「已取到价 0 条」，件本身却是齐的。
    """
    from tools.reports import chk_export_pack as gate

    client = _client(tmp_path, monkeypatch)
    pid = _import(client, SAMPLE_2013, SYS13)
    r = _export(client, pid, SYS13, PROF13, labor_price=LABOR_19)
    assert r.status_code == 200, r.text
    path = Path(r.json()["path"])
    assert len(r.json()["alt_calibers"]) >= 12, r.json()["alt_calibers"]

    gate.OK.clear()
    gate.BAD.clear()
    gate.check_one(path)
    assert not gate.BAD, gate.BAD
    assert any("已取到价 6 条" in line for line in gate.OK), gate.OK


# ------------------------------------------------------------------ ④ 不写死 19# 数
def test_alt_numbers_come_from_this_projects_pricing(tmp_path, monkeypatch):
    """换一本工程，对照数就得换成它自己的：件里不得残留 19#楼的单条数。"""
    client = _client(tmp_path, monkeypatch)
    pid = _import(client, SAMPLE_2008, SYS08)

    r = _export(client, pid, SYS08, "建筑工程")
    assert r.status_code == 200, r.text
    body = r.json()
    labels = [a["label"] for a in body["alt_calibers"]]
    assert labels, "nas 件也应有单条口径对照数：%s" % body
    blob = json.dumps(body["alt_calibers"], ensure_ascii=False)
    assert "5,246.48" not in blob, "对照数疑似写死 19#楼：%s" % blob
    for value in (a["A"] for a in body["alt_calibers"]):
        assert value and value != "0.00", body["alt_calibers"]
