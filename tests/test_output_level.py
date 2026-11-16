# -*- coding: utf-8 -*-
"""出件级别判据的验收用例：别让注释决定正文。

派工依据（Chief 2026-11-16）：把「出件级别看金额不看抬头」写成一条判据。

背景：口径示范件的 2013 表-05 抬头缺 15 槽（合成样例无出件 json），但表内金额齐全。
若按「抬头缺源 → 整表降级为试算件」，等于让注释决定正文；反过来「抬头填得全就给审定件」，
则会让缺源金额蒙混出去。两个方向都要钉住。
"""
import os
import sys

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WS, "tools", "qa"))

import output_level_gate as G  # noqa: E402


# ── 允许的方向 ────────────────────────────────────────────
def test_amounts_complete_can_be_issued_even_with_missing_head():
    """金额齐全 + 抬头缺 15 槽 → 仍应「可出审定件」（抬头缺源不降级）。"""
    assert G.expected_level(True, 15) == G.LEVEL_OK
    assert G.check(G.LEVEL_OK, True, 15)["status"] == "PASS"


def test_amounts_missing_must_be_unverified_even_with_full_head():
    """金额缺源 + 抬头全填 → 必须试算件（抬头填得全也不许升）。"""
    assert G.expected_level(False, 0) == G.LEVEL_UNVER
    assert G.check(G.LEVEL_UNVER, False, 0)["status"] == "PASS"


# ── 两个方向都不许写反 ────────────────────────────────────
def test_downgrade_because_of_head_is_red():
    """因为抬头缺源就把整表降级 → 红（让注释决定正文）。"""
    r = G.check(G.LEVEL_UNVER, True, 15, where="示范件 2013 表-05")
    assert r["status"] == "FAIL", r
    assert "应得" in r["detail"]


def test_upgrade_because_of_head_is_red():
    """因为抬头填全就把缺源金额升成审定件 → 红（注释给正文背书）。"""
    r = G.check(G.LEVEL_OK, False, 0, where="缺源件")
    assert r["status"] == "FAIL", r


def test_head_slots_argument_is_ignored():
    """抬头槽数不参与判定：0 与 99 结果相同。"""
    for slots in (0, 1, 15, 99):
        assert G.expected_level(True, slots) == G.LEVEL_OK
        assert G.expected_level(False, slots) == G.LEVEL_UNVER


# ── 声明字符串的边界 ──────────────────────────────────────
def test_declaration_must_not_contain_contradiction():
    """「可出审定件（不出审定件）」这种自相矛盾的声明必须红。"""
    r = G.check("可出审定件（不出审定件）", True, 15)
    assert r["status"] == "FAIL", r


def test_empty_declaration_is_red():
    assert G.check("", True, 0)["status"] == "FAIL"


# ── 自证（脚本自带 5 例）────────────────────────────────
def test_module_selftest_passes():
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(WS, "tools", "qa", "output_level_gate.py")],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "OUTPUT_LEVEL_SELFTEST=PASS" in r.stdout
