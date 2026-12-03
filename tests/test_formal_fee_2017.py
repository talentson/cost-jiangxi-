# -*- coding: utf-8 -*-
"""2017 正式取费验收：合成锚点差 0.00，合盛路不完整输入不是差 0.00，正式入口不传措施费覆盖。"""
from __future__ import annotations

import importlib.util
import inspect
import json
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
ENGINE = REPO / "tools" / "engine"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "formal_fee_2017"
SOURCE_TOTAL_HESHENG = 9699371.21


def _load(name: str, fname: str):
    spec = importlib.util.spec_from_file_location(name, ENGINE / fname)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {ENGINE / fname}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cost_cli = _load("cost_cli_formal_fee", "cost_cli.py")


def _project(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _money(result: dict, key: str) -> float:
    assert key in result, f"missing {key} in {sorted(result)}"
    return float(result[key])


def test_anchor_single_szjz_matches_official_rates():
    result = cost_cli.run(_project("anchor_single_szjz.json"))
    assert _money(result, "规费") == 23400.00
    assert _money(result, "总价措施费") == 16500.00
    assert _money(result, "税前工程造价") == 1039900.00
    assert _money(result, "税金") == 93591.00
    assert _money(result, "费用合计") == 1133491.00
    assert result.get("措施费覆盖") is None


def test_anchor_multi_units_each_specialty():
    result = cost_cli.run(_project("anchor_multi_units.json"))
    assert int(result.get("单位工程数") or 0) == 2
    parts = {row["单位工程"]: row for row in result["分专业"]}
    assert _money(parts["甲"], "规费") == 23400.00
    assert _money(parts["甲"], "总价措施费") == 16500.00
    assert _money(parts["甲"], "税前工程造价") == 839900.00
    assert _money(parts["乙"], "规费") == 4980.00
    assert _money(parts["乙"], "总价措施费") == 3526.00
    assert _money(parts["乙"], "税前工程造价") == 208506.00
    assert _money(result, "税前工程造价") == 1048406.00
    assert _money(result, "税金") == 94356.54
    assert _money(result, "费用合计") == 1142762.54
    assert result.get("措施费覆盖") is None


def test_hesheng_incomplete_is_not_zero_delta():
    result = cost_cli.run(_project("hesheng_incomplete_szjz.json"))
    assert _money(result, "规费") == 240845.32
    # 逐项舍入 140772.48，禁止用 853166.59×16.50% 一次舍入的 140772.49
    assert _money(result, "总价措施费") == 140772.48
    assert _money(result, "税前工程造价") == 9464812.98
    assert _money(result, "税金") == 851833.17
    assert _money(result, "费用合计") == 10316646.15
    after = _money(result, "下浮后总造价")
    assert after == 9749230.61
    assert after != SOURCE_TOTAL_HESHENG
    assert round(after - SOURCE_TOTAL_HESHENG, 2) == 49859.40
    assert result.get("措施费覆盖") is None


def test_cost_cli_does_not_pass_measure_override():
    source = inspect.getsource(cost_cli.run)
    assert "measure_override" not in source
    result = cost_cli.run(_project("anchor_single_szjz.json"))
    assert result.get("措施费覆盖") is None

def test_fee_engine_module_doc_mentions_machinery_base():
    fee = _load("fee_engine_formal_fee", "fee_engine.py")
    doc = fee.__doc__ or ""
    assert "基数均为「定额人工费」" not in doc
    assert "定额机械费" in doc
