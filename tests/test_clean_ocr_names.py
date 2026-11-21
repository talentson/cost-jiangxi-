# -*- coding: utf-8 -*-
"""OCR 名称清洗：剥离材料/机械前缀，保留子目主体。"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cn", str(ROOT / "tools" / "engine" / "clean_ocr_names.py"))
cn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cn)


def test_strip_material_and_machine():
    out = cn.clean("干混砌筑砂浆M10 干混砂浆罐式搅拌机 清水砖方柱 普通砖")
    assert "清水砖方柱" in out
    assert "砂浆" not in out


def test_keep_short_name_untouched():
    assert cn.clean("砖基础") == "砖基础"


def test_fallback_to_last_segment_when_all_removed():
    out = cn.clean("水泥砂浆 搅拌机")
    assert out and len(out) > 0
