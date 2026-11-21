# -*- coding: utf-8 -*-
"""旧序列定额库解析：单位白名单 + 名称过滤（不依赖本机 GBQ）。"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("old", str(ROOT / "tools" / "engine" / "parse_gbq_old_quota.py"))
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)


def test_parse_file_filters_garbage_and_keeps_real(tmp_path):
    raw = (b"\x01" + "拆除砼侧石".encode("gb18030") + b"\x04" + b"100m\x00"
           + b"\x02" + "呺Q胳園".encode("gb18030") + b"\x04" + b"xxx\x00"
           + b"\x03" + "人工挖土方".encode("gb18030") + b"\x04" + b"m3\x00")
    p = tmp_path / "子目数据.dat"
    p.write_bytes(raw)
    best = {}
    old.parse_file(str(p), best)
    names = list(best)
    assert "拆除砼侧石" in names
    assert "人工挖土方" in names
    assert all(u for u in best.values())
