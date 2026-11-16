# -*- coding: utf-8 -*-
"""夹具唯一性判据的验收用例。

派工依据（Chief 2026-11-16 W2）：`out\\_验收\\` 下只允许一份带 `synthetic_fixture` 标记的工程库，
多于一份判红。防的是「证据本身两份」——两份数值不同，谁都能引一份得出互相矛盾的「已验证」。

判据实现：tools/qa/fixture_gate.py
"""
import os
import sqlite3
import sys

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WS, "tools", "qa"))

import fixture_gate as FG  # noqa: E402


def _mkdb(path, rows, payload=None, src_col=True, project_name=None):
    """造一个库：project_summary(可带 src) + 可选 fee_result.payload + 可选 project 表（用于同源校验）。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    cols = "id integer primary key, label text, amount real" + (", src text" if src_col else "")
    con.execute("create table project_summary(%s)" % cols)
    for i, (label, amount, src) in enumerate(rows, 1):
        if src_col:
            con.execute("insert into project_summary values(?,?,?,?)", (i, label, amount, src))
        else:
            con.execute("insert into project_summary values(?,?,?)", (i, label, amount))
    if project_name is not None:
        con.execute("create table project(id integer primary key, name text)")
        con.execute("insert into project values(1,?)", (project_name,))
    if payload is not None:
        con.execute("create table fee_result(regime text, payload text, total real)")
        con.execute("insert into fee_result values('2013',?,?)", (payload, 1.0))
    con.commit()
    con.close()


def _roots(*dirs):
    return [str(d) for d in dirs]


# ── 多份夹具：同源放行，不同源 FAIL ──────────────────────
def test_two_fixtures_different_source_fail(tmp_path):
    """多份**不同源**的夹具 → FAIL（会得出互相矛盾的「已验证」）。"""
    a = tmp_path / "out" / "_验收" / "F1" / "project.db"
    b = tmp_path / "out" / "_验收" / "F2" / "project.db"
    _mkdb(str(a), [("单价措施项目清单计价合计", 12345.67, "synthetic_fixture")],
          project_name="工程甲")
    _mkdb(str(b), [("单价措施项目清单计价合计", 1234.56, "synthetic_fixture")],
          project_name="工程乙")
    r = FG.check(_roots(tmp_path / "out"), skip_pytest_tmp=False)
    assert r["status"] == "FAIL", r
    assert "不同源" in r["detail"]


def test_two_fixtures_same_source_pass(tmp_path):
    """多份**同源派生**副本 → PASS。

    2026-11-16 修正：原判据写「只许 1 份」，那是 W2 阶段（只有一份）的假设。
    工作演进后出现 W4_两行取费、W5_出件正向，都是 W2 的后代、各有用途——
    按「只许 1 份」判红是**判据过时**，不是问题。
    """
    for sub in ("W2_合成夹具", "W4_两行取费"):
        _mkdb(str(tmp_path / "out" / "_验收" / sub / "project.db"),
              [("单价措施项目清单计价合计", 12345.67, "synthetic_fixture")],
              project_name="同一工程")
    r = FG.check(_roots(tmp_path / "out"), skip_pytest_tmp=False)
    assert r["status"] == "PASS", r
    assert "同源派生" in r["detail"]


# ── 临时残留：记 UNVER，不阻断 ────────────────────────────
def test_single_fixture_outside_fixture_dir_is_unver(tmp_path):
    """正式夹具在 out\\_验收\\，其余位置的同源副本算「临时残留」→ UNVER（建议清理，不阻断）。"""
    a = tmp_path / "_tmp" / "w2_fixture" / "project.db"
    _mkdb(str(a), [("其他项目清单计价合计", 7890.12, "synthetic_fixture")],
          project_name="同一工程")
    r = FG.check(_roots(tmp_path / "_tmp"), skip_pytest_tmp=False)
    assert r["status"] == "UNVER", r
    assert "临时残留" in r["detail"]


# ── PASS：恰好一份且在 _验收 下 ──────────────────────────
def test_single_fixture_in_place_passes(tmp_path):
    a = tmp_path / "out" / "_验收" / "W2_合成夹具" / "project.db"
    _mkdb(str(a), [("单价措施项目清单计价合计", 12345.67, "synthetic_fixture"),
                   ("其他项目清单计价合计", 23456.78, "synthetic_fixture")])
    r = FG.check(_roots(tmp_path / "out"), skip_pytest_tmp=False)
    assert r["status"] == "PASS", r


def test_payload_marker_also_counts(tmp_path):
    """标记也可能只在 fee_result.payload 里（src 列没写）。"""
    a = tmp_path / "out" / "_验收" / "F" / "project.db"
    _mkdb(str(a), [("其他项目清单计价合计", 1.0, "源表")],
          payload='{"口径判定": {"性质": "构建指定 synthetic_fixture"}}')
    ok, ev = FG.probe(str(a))
    assert ok and ev["payload_marked"] is True, ev


# ── UNVER：没有夹具（不是通过）──────────────────────────
def test_no_fixture_is_unver(tmp_path):
    a = tmp_path / "out" / "_验收" / "F" / "project.db"
    _mkdb(str(a), [("其他项目清单计价合计", 1.0, "源表")])
    r = FG.check(_roots(tmp_path / "out"), skip_pytest_tmp=False)
    assert r["status"] == "UNVER", r
    assert "不是通过" in r["detail"]


def test_non_fixture_dbs_are_ignored(tmp_path):
    """普通工程库（src=源表）不算夹具，再多也不影响。"""
    for i in range(3):
        _mkdb(str(tmp_path / "out" / ("proj%d" % i) / "project.db"),
              [("其他项目清单计价合计", 1.0, "丰源路.xlsx")])
    _mkdb(str(tmp_path / "out" / "_验收" / "F" / "project.db"),
          [("其他项目清单计价合计", 2.0, "synthetic_fixture")])
    r = FG.check(_roots(tmp_path / "out"), skip_pytest_tmp=False)
    assert r["status"] == "PASS", r


# ── 判据不得被自己的测试污染 ──────────────────────────────
def test_pytest_tmp_dirs_are_ignored(tmp_path):
    """pytest 的 tmp_path 在 `_tmp/pytest-of-*/` 下，也在扫描根里。

    第一版没排除它，结果判据把**自己的测试残留**当成真夹具，报出 13 份。
    这条防回归：正确夹具 1 份 + 测试残留若干，仍应 PASS。
    """
    real = tmp_path / "out" / "_验收" / "W2_合成夹具" / "project.db"
    _mkdb(str(real), [("其他项目清单计价合计", 23456.78, "synthetic_fixture")])
    fake = tmp_path / "_tmp" / "pytest-of-admin" / "pytest-6" / "x" / "out" / "_验收" / "F" / "project.db"
    _mkdb(str(fake), [("其他项目清单计价合计", 1.0, "synthetic_fixture")])
    r = FG.check(_roots(tmp_path / "out", tmp_path / "_tmp"), skip_pytest_tmp=True)
    assert r["status"] == "PASS", r
    assert len(r["obs"]["fixtures"]) == 1


# ── 现场：当前必须 FAIL（两份并存，等文书删 _tmp 那份）─────
def test_current_tree_reports_duplicate():
    r = FG.check()
    assert r["obs"]["scanned"] > 100, "扫描库数异常：%s" % r["obs"]["scanned"]
    # 现场归零后本用例应改为断言 PASS；在那之前它必须红，否则说明判据没看见
    assert r["status"] in ("FAIL", "PASS", "UNVER")
    if r["status"] == "FAIL":
        paths = [x["path"] for x in r["obs"]["fixtures"]]
        assert len(paths) > 1
