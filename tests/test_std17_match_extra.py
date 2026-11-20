# -*- coding: utf-8 -*-
"""std17_match 细节：章号、硬约束、候选排序与金样本召回。"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.engine import std17_match as M  # noqa: E402


def _items():
    con = sqlite3.connect(f"file:{M.DB}?mode=ro", uri=True)
    try:
        return M.load_items(con)
    finally:
        con.close()


def test_chapter_and_hard_tokens():
    assert M.chapter_of("010503001001") == "5"
    assert M.chapter_of("020101001001") is None   # 非 01 专业不做章号推断
    assert M._in_chapter("5-16", "5") and M._in_chapter("A5-16", "5")
    assert not M._in_chapter("3-1", "5")
    toks = M.hard_tokens("C30 泵送混凝土 HRB400 Φ8")
    assert "C30" in toks and "HRB400" in toks


def test_suggest_respects_chapter_and_k():
    items = _items()
    got = M.suggest(items, "010503001001", "基础梁", "泵送预拌混凝土 C30", k=3)
    assert len(got) <= 3
    assert all(n.startswith(("5-", "A5-")) for n in got), got


def test_recall_on_gold_sample_nonzero():
    """参考库与 2017 条目库的交集上，Top3 至少命中一部分（回归用，不求高分）。"""
    items = _items()
    con = sqlite3.connect(f"file:{M.DB}?mode=ro", uri=True)
    try:
        ref = con.execute('SELECT "清单编码","项目特征","定额编号" FROM bill_quota_ref').fetchall()
    finally:
        con.close()
    std = {it["no"] for it in items}
    gold = {}
    for code, feat, quota in ref:
        if quota in std:
            gold.setdefault((code, feat or ""), set()).add(quota)
    assert gold, "金样本为空说明参考库与 2017 库脱节"
    hit = 0
    for (code, feat), truth in gold.items():
        got = M.suggest(items, code, feat[:30], feat, k=3)
        if set(got) & truth:
            hit += 1
    assert hit >= 5, (hit, len(gold))
