# -*- coding: utf-8 -*-
"""NAS 计价书表-09：从本地已转换样本抽取清单→定额配对。"""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

from tools.engine.extract_nas_pairs import pairs_from_book

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "_tmp" / "lo_out" / "建筑工程.xlsx"

# 与 Task 2 / tools.import_.gccp_xlsx.CODE_RE 一致：
# 9 位或 12 位数字，以及补充清单（如 04B001）。
BILL_CODE_RE = re.compile(r"^(?:\d{9}|\d{12}|\d{2}[A-Z]\d{3})$")
# 定额编号形如 A1-130、A10-32、1-25（恰好一条，不含「1-25、1-26」多编号块）。
QUOTA_NO_RE = re.compile(r"^[A-Z]{0,2}\d{1,2}-\d{1,3}$")


def test_local_nas_sample_yields_at_least_50_pairs():
    assert SAMPLE.is_file(), "缺少本地已转换样本：%s" % SAMPLE
    pairs = pairs_from_book(str(SAMPLE))
    assert len(pairs) >= 50, "配对数不足 50：实际 %d（样本 %s）" % (len(pairs), SAMPLE)
    seen = set()
    for item in pairs:
        assert isinstance(item, tuple) and len(item) == 4, "元组形状应为 4 元，实际 %r" % (item,)
        bill, quota, name, qty = item
        assert isinstance(bill, str) and BILL_CODE_RE.fullmatch(bill), "清单编码不合格：%r" % (bill,)
        assert isinstance(quota, str) and QUOTA_NO_RE.fullmatch(quota), "定额编号不合格：%r" % (quota,)
        assert isinstance(name, str) and name.strip(), "定额名称为空：%s / %s" % (bill, quota)
        assert isinstance(qty, Decimal), "含量必须是 Decimal，实际 %s %r" % (type(qty).__name__, qty)
        key = (bill, quota)
        assert key not in seen, "返回值含重复键 清单编码+定额编号：%s / %s" % key
        seen.add(key)
