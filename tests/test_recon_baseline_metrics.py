# -*- coding: utf-8 -*-
"""Task 6 基线指标回归（含 Fix round 1 语义守卫；临时 sqlite，不碰真实库）。"""


# ------------------------------------------------------------------- brief 原 3 用例


def test_coverage_counts_hit_and_miss(tmp_path):
    import sqlite3
    from tools.qa.recon.baseline_metrics import coverage
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 基价 text, 单位系数 text)")
    con.executemany("insert into quota values(?,?,?,?)", [("tj2005","A1-1","238.53","100"),("tj2005","A1-2","10","1")])
    con.commit(); con.close()
    got = coverage(["A1-1", "A1-9"], str(db))
    assert got == {"total": 2, "hit": 1, "miss": 1, "by_lib": {"tj2005": 1}, "error": ""}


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


# --------------------------------------------------- Fix round 1 新增回归（Critical 1）


def test_coverage_counts_rows_including_duplicates(tmp_path):
    """M1 按行：重复号重复计 hit；by_lib 仍按不同编号。"""
    import sqlite3
    from tools.qa.recon.baseline_metrics import coverage
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 基价 text, 单位系数 text)")
    con.execute("insert into quota values(?,?,?,?)", ("tj2005", "A1-1", "238.53", "100"))
    con.commit(); con.close()
    got = coverage(["A1-1", "A1-1", "A1-9"], str(db))
    assert got["total"] == 3
    assert got["hit"] == 2
    assert got["miss"] == 1
    assert got["by_lib"] == {"tj2005": 1}
    assert got["error"] == ""


# --------------------------------------------------- Fix round 1 新增回归（Critical 2）


def test_l1_not_comparable_breakdown_and_invariant(tmp_path):
    """brief 5 行：miss 只算「不在库」，换/单位不符分列 not_comparable，恒等式闭合。"""
    import sqlite3
    from tools.qa.recon.baseline_metrics import l1_baseline
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 单位 text, 基价 text, 单位系数 text)")
    con.executemany("insert into quota values(?,?,?,?,?)", [
        ("tj2005", "A1-1", "m2", "238.53", "100"),
        ("tj2005", "A1-2", "m3", "10", "1"),
    ])
    con.commit(); con.close()
    rows = [
        {"code": "A1-1",   "unit": "m2", "qty": "1", "amount": "238.53"},
        {"code": "A1-1",   "unit": "m2", "qty": "1", "amount": "2.39"},
        {"code": "A1-1换", "unit": "m2", "qty": "1", "amount": "238.53"},
        {"code": "A1-2",   "unit": "m2", "qty": "1", "amount": "10"},
        {"code": "A1-9",   "unit": "m2", "qty": "1", "amount": "10"},
    ]
    got = l1_baseline(rows, str(db))
    assert got["total"] == 5
    assert got["comparable"] == 2
    assert got["hit"] == 1
    assert got["diff"] == 1
    assert got["miss"] == 1
    assert got["not_comparable"] == {
        "huan": 1, "unit_mismatch": 1, "no_qty": 0, "no_amount": 0, "ambiguous": 0}
    assert got["total"] == got["comparable"] + got["miss"] + sum(got["not_comparable"].values())
    assert got["rate"] == "50.0%"


def test_l1_all_not_comparable_reasons_are_disjoint(tmp_path):
    """五种非 comparable 原因各计一次且与 miss/comparable 互斥。"""
    import sqlite3
    from tools.qa.recon.baseline_metrics import l1_baseline
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 单位 text, 基价 text, 单位系数 text)")
    con.executemany("insert into quota values(?,?,?,?,?)", [
        ("tj2005", "A1-1", "m2", "100", "1"),
        ("tj2005", "B2-1", "m3", "200", "1"),
        ("sz2006", "C3-1", "m2", "300", "1"),
        ("sz2006", "C3-1", "m2", "999", "1"),  # 同号多价 → ambiguous
    ])
    con.commit(); con.close()
    rows = [
        {"code": "A1-1",   "unit": "m2", "qty": "0", "amount": "100"},      # no_qty
        {"code": "A1-1",   "unit": "m2", "qty": "1", "amount": None},       # no_amount
        {"code": "B2-1",   "unit": "m2", "qty": "1", "amount": "200"},      # unit_mismatch
        {"code": "C3-1",   "unit": "m2", "qty": "1", "amount": "300"},      # ambiguous
        {"code": "A1-1换", "unit": "m2", "qty": "1", "amount": "100"},      # huan
        {"code": "Z9-9",   "unit": "m2", "qty": "1", "amount": "1"},        # miss
        {"code": "A1-1",   "unit": "m2", "qty": "1", "amount": "100"},      # comparable hit
    ]
    got = l1_baseline(rows, str(db))
    assert got["comparable"] == 1 and got["hit"] == 1 and got["diff"] == 0
    assert got["miss"] == 1
    assert got["not_comparable"] == {
        "huan": 1, "unit_mismatch": 1, "no_qty": 1, "no_amount": 1, "ambiguous": 1}
    assert got["total"] == got["comparable"] + got["miss"] + sum(got["not_comparable"].values())
    assert got["rate"] == "100.0%"


# --------------------------------------------------- Fix round 1 新增回归（Important 4）


def test_coverage_missing_db_reports_error(tmp_path):
    """缺库 → 0 计数 + error 留痕，不抛。"""
    from tools.qa.recon.baseline_metrics import coverage
    missing = str(tmp_path / "nope.sqlite")
    got = coverage(["A1-1"], missing)
    assert got["total"] == 1
    assert got["hit"] == 0
    assert got["miss"] == 1
    assert got["by_lib"] == {}
    assert "缺库" in got["error"]


def test_coverage_corrupt_db_raises_runtimeerror(tmp_path):
    """损坏库 → RuntimeError（不可读报原因，不能当 0）。"""
    import pytest
    from tools.qa.recon.baseline_metrics import coverage
    bad = tmp_path / "bad.sqlite"
    bad.write_bytes(b"this is definitely not a sqlite database\n" * 8)
    with pytest.raises(RuntimeError, match="只读读取失败"):
        coverage(["A1-1"], str(bad))


# --------------------------------------------------- Fix round 2 新增回归（unit factor）


def test_base_unit_strips_leading_multiplier():
    """定额单位前置倍数（整数/小数/带空白）剥掉后再走 _unit_key。"""
    from tools.qa.recon.baseline_metrics import _base_unit
    cases = {
        "100m2": "m2", "10m3": "m3", "1000m3": "m3", "100m²": "m2",
        "m2": "m2", "t": "t", "12.5m2": "m2", "100 m3": "m3",
    }
    for raw, expected in cases.items():
        assert _base_unit(raw) == expected, (raw, _base_unit(raw), expected)


def test_l1_unit_factor_anchor_is_comparable_hit(tmp_path):
    """真实语料锚：源单位 100m2 必须 comparable+hit，不能算 unit_mismatch。

    来源（2026-11-23 实跑归因 out/qa/recon/metrics.json）：A1-1 行 unit=100m2、
    qty=38.406，库内 base=238.53 / 单位系数=100。238.53×38.406=9160.98318，
    与同一次实测的 amount=9160.98 差 0.00318 ≤ 0.01；同组数据同一次复算，不跨组拼对。
    """
    import sqlite3
    from tools.qa.recon.baseline_metrics import l1_baseline
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 单位 text, 基价 text, 单位系数 text)")
    con.execute("insert into quota values(?,?,?,?,?)", ("tj2005", "A1-1", "m2", "238.53", "100"))
    con.commit(); con.close()
    got = l1_baseline(
        [{"code": "A1-1", "unit": "100m2", "qty": "38.406", "amount": "9160.98"}],
        str(db))
    assert got["comparable"] == 1
    assert got["hit"] == 1
    assert got["diff"] == 0
    assert got["miss"] == 0
    assert got["not_comparable"]["unit_mismatch"] == 0


def test_l1_real_unit_mismatch_still_rejected(tmp_path):
    """剥倍数不能掩盖真单位不符：A1-2 行 m2 vs 库 m3 仍记 unit_mismatch。"""
    import sqlite3
    from tools.qa.recon.baseline_metrics import l1_baseline
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 单位 text, 基价 text, 单位系数 text)")
    con.execute("insert into quota values(?,?,?,?,?)", ("tj2005", "A1-2", "m3", "10", "1"))
    con.commit(); con.close()
    got = l1_baseline(
        [{"code": "A1-2", "unit": "m2", "qty": "1", "amount": "10"}], str(db))
    assert got["comparable"] == 0
    assert got["not_comparable"]["unit_mismatch"] == 1
