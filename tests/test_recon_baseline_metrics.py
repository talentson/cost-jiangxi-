# -*- coding: utf-8 -*-
"""Task 6: 基线指标 M1/M2/M3 的失败用例（临时 sqlite，不碰真实库、只读）。"""


def test_coverage_counts_hit_and_miss(tmp_path):
    import sqlite3
    from tools.qa.recon.baseline_metrics import coverage
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 基价 text, 单位系数 text)")
    con.executemany("insert into quota values(?,?,?,?)", [("tj2005","A1-1","238.53","100"),("tj2005","A1-2","10","1")])
    con.commit(); con.close()
    got = coverage(["A1-1", "A1-9"], str(db))
    assert got == {"total": 2, "hit": 1, "miss": 1, "by_lib": {"tj2005": 1}}


def test_official_2017_missing_table_returns_zeros(tmp_path):
    import sqlite3
    from tools.qa.recon.baseline_metrics import official_2017
    db = tmp_path / "d.sqlite"
    sqlite3.connect(db).close()
    assert official_2017(str(db)) == {"total": 0, "parse_ok": 0, "verified": 0}


def test_l1_comparable_excludes_huan_and_unit_mismatch(tmp_path):
    import sqlite3
    from tools.qa.recon.baseline_metrics import l1_baseline
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 单位 text, 基价 text, 单位系数 text)")
    con.executemany("insert into quota values(?,?,?,?,?)", [
        ("tj2005","A1-1","m2","238.53","100"),
        ("tj2005","A1-2","m3","10","1"),
    ])
    con.commit(); con.close()
    rows = [
        {"code":"A1-1","unit":"m2","qty":"1","amount":"238.53"},   # comparable hit
        {"code":"A1-1","unit":"m2","qty":"1","amount":"2.39"},     # comparable diff
        {"code":"A1-1换","unit":"m2","qty":"1","amount":"238.53"}, # 换 → 不算 comparable
        {"code":"A1-2","unit":"m2","qty":"1","amount":"10"},       # 单位不符 → 不算
        {"code":"A1-9","unit":"m2","qty":"1","amount":"10"},       # 不在库 → miss
    ]
    got = l1_baseline(rows, str(db))
    assert got["total"] == 5
    assert got["comparable"] == 2
    assert got["hit"] == 1
    assert got["diff"] == 1
