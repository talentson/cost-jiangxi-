# -*- coding: utf-8 -*-
"""定额推荐：房建/装饰/安装可出候选；市政因名称加密明确返回空。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.engine.quota_suggest import suggest  # noqa: E402


def _has_db():
    return (Path(__file__).resolve().parents[1] / "out" / "sjms_quota.sqlite").is_file()


def test_fangjian_hits_expected_quota():
    if not _has_db():
        pytest.skip("缺库")
    r = suggest("010401001", "砖基础", "M10水泥砂浆砌MU10砖", k=3, unit_hint="m3")
    assert r and r[0].score >= 50
    assert "砖基础" in r[0].name


def test_install_returns_candidates():
    if not _has_db():
        pytest.skip("缺库")
    r = suggest("030404017", "配电箱", "落地式", k=3)
    assert r and any("配电箱" in x.name for x in r[:3])


def test_municipal_uses_ocr_book_table():
    """市政定额名加密，改用定额书 OCR 表：应能给出候选（可能分数不高）。"""
    if not _has_db():
        pytest.skip("缺库")
    r = suggest("040101001", "挖一般土方", "", k=3, unit_hint="m3")
    assert r, "市政应有候选（quota_book_ocr）"
    assert all(x.quota for x in r)
