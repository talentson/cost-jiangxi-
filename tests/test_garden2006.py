# -*- coding: utf-8 -*-
"""2006 版园林：dat 解析 + 版次过滤（不依赖本机 GBQ 安装）。"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "_pylibs2"))

spec = importlib.util.spec_from_file_location("g6", str(ROOT / "tools" / "engine" / "parse_gbq_garden2006.py"))
g6 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g6)


def test_parse_one_extracts_name_and_unit(tmp_path):
    raw = (b"\x01\x02" + "伐树 树干胸径10~20cm".encode("gb18030") + b"\x04"
           + "10株".encode("gb18030") + b"\x00"
           + b"\x03" + "栽植花卉 木本花".encode("gb18030") + b"\x00")
    p = tmp_path / "子目数据.dat"
    p.write_bytes(raw)
    rows = g6._parse_one(str(p), set())
    names = [n for n, _ in rows]
    assert any("伐树" in n for n in names), rows
    assert all("\x00" not in n and "\x01" not in n for n in names)


def test_edition_filter_confines_results():
    db = ROOT / "out" / "sjms_quota.sqlite"
    if not db.is_file():
        import pytest
        pytest.skip("缺库")
    from tools.engine.quota_suggest import suggest
    rows = suggest("050102001", "栽植乔木", k=5, edition="2006")
    if not rows:
        import pytest
        pytest.skip("无 2006 数据")
    assert all("园林2006" in r.src for r in rows), [r.src for r in rows]
