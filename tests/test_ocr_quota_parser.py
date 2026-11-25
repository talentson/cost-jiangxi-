# -*- coding: utf-8 -*-
"""定额书 OCR 解析：编号列对齐、计量单位提取、名称清洗（不跑 OCR 引擎）。"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# 本机 cp313 依赖已装；不再把 cp312 的 _pylibs2 插到 sys.path[0]（会盖住本机 numpy）。

spec = importlib.util.spec_from_file_location("oq", str(ROOT / "tools" / "engine" / "ocr_jiangxi_quota.py"))
oq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oq)


def item(t, cx, cy, s=1.0):
    return (t, cx, cy, s)


def test_parse_page_pairs_codes_with_names_and_unit():
    items = [
        item("计量单位：1000m²", 300, 120),
        item("定额编号", 100, 200),
        item("1-1-229", 320, 205),
        item("1-1-230", 520, 205),
        item("反铲挖掘机不装车", 330, 240),
        item("三类土 3304.38 340.00", 330, 262),
        item("反铲挖掘机装车", 530, 240),
        item("四类土 4506.20", 530, 262),
    ]
    rows = oq.parse_page(items)
    assert len(rows) == 2
    a, b = rows
    assert a["code"] == "1-1-229" and a["unit"] == "1000m²"
    assert "反铲挖掘机不装车" in a["name"]
    assert "3304.38" not in a["name"], a["name"]      # 基价数字要清掉
    assert b["code"] == "1-1-230" and "四类土" in b["name"]


def test_parse_page_without_codes_returns_empty():
    assert oq.parse_page([item("工作内容：挖土", 300, 200)]) == []


def test_legacy_injection_is_cp_tag_aware():
    legacy = ROOT / "_pylibs2"
    assert oq._legacy_inject_path((3, 12), False, ROOT) == legacy
    assert oq._legacy_inject_path((3, 13), False, ROOT) is None
    assert oq._legacy_inject_path((3, 12), True, ROOT) is None
    assert oq._legacy_inject_path((3, 12), False, ROOT / "missing") is None
