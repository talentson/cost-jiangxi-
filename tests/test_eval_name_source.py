# -*- coding: utf-8 -*-
"""守住「评测名称来源」这条口径（2026-11-17 实测教训）。

清单编码前 9 位**不唯一**对应 std13 标准项目名称：
原计价书 010401006001 是「垫层」，std13 前 9 位给的是「空斗墙」。
评测若用 std13 名称，同一批配对的 Top1 会从 45% 被压到 2.5%（18 倍误差）。
"""
import os
import sys

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WS not in sys.path:
    sys.path.insert(0, WS)

from tools.engine.eval_match_gold import NAME_COLS  # noqa: E402
from tools.engine.extract_nas_pairs import _bill_header_in_row  # noqa: E402


def test_name_cols_priority_is_source_text_first():
    """表内原文列必须排在 std13 回退之前。"""
    assert NAME_COLS[0] == "清单名称"
    assert NAME_COLS[1] == "项目名称"
    assert "名称" in NAME_COLS


def test_bill_header_row_returns_original_bill_name():
    """「项目编码」行必须带回同行的「项目名称」原文。"""
    assert _bill_header_in_row(("项目编码", "010401006001", "项目名称", "垫层")) == (
        "010401006001",
        "垫层",
    )
    assert _bill_header_in_row(("项目编码", "010101001001", "项目名称", "平整场地")) == (
        "010101001001",
        "平整场地",
    )


def test_bill_header_row_rejects_quota_row_and_blank():
    """定额行/空行不得被当成清单行（否则清单名称会串到定额名下）。"""
    assert _bill_header_in_row(("A4-13", "混凝土 垫层", "m3", "0.1")) is None
    assert _bill_header_in_row(("", "", "", "")) is None
    assert _bill_header_in_row(("编码", "名称", "定额单位", "数量")) is None


def test_billname_extraction_carries_name_not_code():
    """带名抽取：清单名称必须是非空原文，且不等于编码本身。"""
    sample = os.path.join(WS, "_tmp", "lo_out", "建筑工程.xlsx")
    if not os.path.isfile(sample):
        import pytest

        pytest.skip("样本不存在：_tmp/lo_out/建筑工程.xlsx")
    from tools.engine.extract_nas_pairs import pairs_with_billname_from_book

    pairs = pairs_with_billname_from_book(sample)
    assert pairs, "应抽出配对"
    named = [p for p in pairs if p[1] and p[1] != p[0]]
    assert len(named) == len(pairs), "每条配对都必须带原表清单名称"
    names = {p[1] for p in pairs}
    assert "垫层" in names or "平整场地" in names
