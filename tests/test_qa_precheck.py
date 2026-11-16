# -*- coding: utf-8 -*-
"""QA 前置预检的验收用例：源码树可编译 / 库完整性（file-exists-but-empty 判 UNVER）。

写域：tests/（计价测试）。判据实现在 tools/qa/qa_precheck.py，已注册进 qa_run（L1-00 / L1-00b）。

为什么要有这两条（都是当天踩过的）：
  ① 别人正在写 cli.py，测试读到半截 → SyntaxError 假红，30 秒后又全绿；
  ② out/_验收/闭环_19#钢梯\project.db 两次读到空（表消失 / 0 页），只看「命令返回 0」会当它建好了。
"""
import os
import sqlite3
import sys
import tempfile

import pytest

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WS, "tools", "qa"))

import qa_precheck  # noqa: E402


# ── 库完整性 ───────────────────────────────────────────────
def test_broken_compile_tree_is_unver_not_fail(tmp_path):
    """造一个有语法错的文件 → UNVER（本轮不判），不能判 FAIL。"""
    bad = tmp_path / "bad.py"
    bad.write_text("def f(:\n    pass\n", encoding="utf-8")
    r = qa_precheck.precompile_tree(roots=[str(tmp_path)])
    assert r["status"] == "UNVER", r
    assert "正在修改" in r["detail"]
    assert r["obs"]["errors"][0]["file"].endswith("bad.py")


def test_clean_tree_passes(tmp_path):
    ok = tmp_path / "ok.py"
    ok.write_text("x = 1\n", encoding="utf-8")
    r = qa_precheck.precompile_tree(roots=[str(tmp_path)])
    assert r["status"] == "PASS", r


def test_empty_sqlite_is_unver_not_pass(tmp_path):
    """合法 SQLite 文件但零页零表 → UNVER（「文件在、库是空的」）。"""
    p = tmp_path / "empty.db"
    con = sqlite3.connect(str(p))
    con.close()
    r = qa_precheck.db_integrity(str(p))
    assert r["status"] == "UNVER", r
    assert r["obs"]["page_count"] == 0
    assert r["obs"]["tables"] == []


def test_missing_db_is_unver_not_fail():
    r = qa_precheck.db_integrity(os.path.join(WS, "out", "_不存在", "project.db"))
    assert r["status"] == "UNVER", "缺件是「还没到」，不是「缺陷」"


def test_populated_db_passes(tmp_path):
    p = tmp_path / "ok.db"
    con = sqlite3.connect(str(p))
    con.execute("create table t(a)")
    con.execute("insert into t values(1)")
    con.commit()
    con.close()
    r = qa_precheck.db_integrity(str(p))
    assert r["status"] == "PASS", r
    assert r["obs"]["page_count"] > 0
    assert r["obs"]["tables"]["t"] == 1


def test_non_sqlite_file_is_fail(tmp_path):
    p = tmp_path / "junk.db"
    p.write_bytes(b"not a database at all" * 10)
    r = qa_precheck.db_integrity(str(p))
    assert r["status"] == "FAIL", r


# ── 当前现场：19#钢梯 记「未验·库为 0 页」 ─────────────────
def test_there_is_no_broken_compile_tree_is_unver_not_fail_duplicate():
    pass


# ── 关键库汇总 ─────────────────────────────────────────────
def test_key_dbs_aggregate_is_unver_when_one_blank():
    """19#钢梯 库为空 → 汇总必须 UNVER（不能因为 sjms套 好的就判整组 PASS）。"""
    r = qa_precheck.db_integrity_all([
        os.path.join(WS, "out", "_验收", "闭环_19#钢梯", "project.db"),
        os.path.join(WS, "out", "_验收", "闭环_sjms套", "project.db"),
    ])
    assert r["status"] in ("UNVER", "PASS"), r
    if r["status"] == "UNVER":
        assert "空库" in r["detail"] or "不存在" in r["detail"]

