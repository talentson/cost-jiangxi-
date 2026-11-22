# -*- coding: utf-8 -*-
"""T-20261122-007：`tools/reports/export_pack.py` 不得再把两套数配成一對。

已公布的三组锚（各自闭合，不得互否）：
  · 按清单量折算：A=19,928.70、总价=26,354.39
  · 单条/按件·库内基价：A=5,246.48、人工=744.48、总价=6,938.11
  · 单条/按件·接人工 64/78 后：A=6,529.52、人工=2,027.52、总价=8,634.87

旧缺陷：文件头注释把 `A=5,246.48/total=8,634.87` 写成一对；`caliber_rows` 的
文档示例又把 A=5,246.48、labor=2,027.52、total=8,634.87 配在一起。前者把
库内基价的 A 接到接人工后的总价上，后者把两次单条复算拼成一行。

本测试读源码文本，比「人眼看一遍」更耐久：改回去就红。
"""
from __future__ import annotations

from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "tools" / "reports" / "export_pack.py"


def _lines() -> list[str]:
    return SRC.read_text(encoding="utf-8").splitlines()


def test_no_line_pairs_base_A_with_labor_total():
    """同一行不得同时出现库内基价 A=5,246.48 与接人工后的总价 8,634.87。"""
    bad = [(i, line) for i, line in enumerate(_lines(), 1)
           if "5,246.48" in line and "8,634.87" in line]
    assert not bad, "旧配对仍在：%s" % bad


def test_no_line_pairs_base_A_with_labor_after_labor():
    """A=5,246.48 那一行不得同时出现接人工后的人工 2,027.52（文档示例的旧形态）。"""
    bad = [(i, line) for i, line in enumerate(_lines(), 1)
           if "5,246.48" in line and "2,027.52" in line]
    assert not bad, "库内基价 A 与接人工人工费被写成一行：%s" % bad


def test_correct_pairs_are_present():
    """清理后必须留下正确配对，避免「删干净了却没写对」。"""
    text = "\n".join(_lines())
    assert "19,928.70" in text and "26,354.39" in text, "按清单量折算的锚丢了"
    assert "5,246.48" in text and "744.48" in text and "6,938.11" in text, \
        "单条/按件·库内基价这一组锚不齐"
    assert "6,529.52" in text and "2,027.52" in text and "8,634.87" in text, \
        "单条/按件·接人工这一组锚不齐"


def test_no_slash_pair_of_base_A_and_labor_total():
    """明文形态 `5,246.48/total=8,634.87` 也不得残留（防止换行绕开逐行检查）。"""
    text = SRC.read_text(encoding="utf-8")
    assert "5,246.48/total=8,634.87" not in text
    assert "A=5,246.48/total=8,634.87" not in text
