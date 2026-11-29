# -*- coding: utf-8 -*-
"""跨路由错误码一致性：同一个异常，`/price` 与 `/export` 必须同码。

现场（2026-11-29 复核，`out/qa/复核_20261129_跨路由错误码与行号.md`）：
    /price  :714  UnmappedProfessionError → 400（与 02 §24.4 一致）
    /export :890  所有 PricingError       → 422（Unmapped 被吞成 422）
后果：前端按 422 判「费率缺源」，会把「专业没配」误分类——前者改选择，后者补数据，处置完全不同。

判据：同一 `profession="明挖工程"`（PROFESSION_LIB 无映射）在两条路由上取到同一个 HTTP 码。
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tools.engine.pricing import PROFESSION_LIB, UnmappedProfessionError
from tools.web.app import app

SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"
SYS13 = "jx-2013-2004"
UNMAPPED = "明挖工程"      # 实测抛 UnmappedProfessionError 的专业名


def _client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(tmp_path / "v1_projects"))
    return TestClient(app)


def _import(client: TestClient) -> str:
    r = client.post("/api/v1/import", json={"path": SAMPLE_2013, "system_id": SYS13})
    assert r.status_code == 200, r.text
    return r.json()["project_id"]


def test_unmapped_profession_is_really_unmapped():
    """先证明夹具成立：这个专业名确实不在映射表里，否则下面的同码断言没意义。"""
    assert UNMAPPED not in PROFESSION_LIB
    assert issubclass(UnmappedProfessionError, Exception)


def test_price_and_export_map_unmapped_profession_to_the_same_code(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    pid = _import(client)
    body = {"system_id": SYS13, "profession": UNMAPPED}

    r_price = client.post("/api/v1/projects/%s/price" % pid, json=body)
    r_export = client.post("/api/v1/projects/%s/export" % pid, json=body)

    assert (r_price.status_code, r_export.status_code) == (400, 400), {
        "price": (r_price.status_code, r_price.text[:200]),
        "export": (r_export.status_code, r_export.text[:200]),
    }
