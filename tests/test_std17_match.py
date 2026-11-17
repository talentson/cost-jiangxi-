# -*- coding: utf-8 -*-
"""2017 候选检索：必须限在清单对应章内，且返回不超过 k 条。"""
from tools.engine import std17_match as M


def test_candidates_stay_in_chapter():
    import sqlite3
    con = sqlite3.connect(f"file:{M.DB}?mode=ro", uri=True)
    items = M.load_items(con)
    con.close()
    got = M.suggest(items, "010503001001", "基础梁", "泵送预拌混凝土 C30", k=5)
    assert got, "应给出候选"
    assert len(got) <= 5
    assert all(n.startswith("5-") or n.startswith("A5-") for n in got), got
