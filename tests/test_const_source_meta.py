# -*- coding: utf-8 -*-
"""元判据「不得自建第二份常量扫描口径」的验收用例。

派工依据（Chief 2026-11-16）：`make_release` 的扫描必须 import 测试的判据，
或至少口径等价，防止两份漂移。这条与文书 C0（判据与文档互校）是同一类。

现场教训：`make_release.py:1333` 曾用 `if ("MEASURE_2013" in _line ...)` 整行子串匹配，
于是 `cli.py:528` 那句**说明性注释**把打包门禁永久判红 —— 判据误报，不是代码没改。
正解不是把注释改成暗号，而是复用同一份「只看引号外代码」的判据。
"""
import os
import sys

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WS, "tools", "qa"))

import const_source_gate as G  # noqa: E402


def _w(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return str(p)


# ── FAIL：自建子串扫描且未复用 ─────────────────────────────
def test_selfmade_scan_without_import_fails(tmp_path):
    p = _w(tmp_path, "mk.py",
           'if ("MEASURE_2013" in _line or "OTHER_ITEMS" in _line):\n    pass\n')
    r = G.meta_check(p)
    assert r["status"] == "FAIL", r
    assert "口径不一致" in r["detail"]


# ── PASS：已复用（两种写法都要认）──────────────────────────
def test_import_reuse_passes(tmp_path):
    p = _w(tmp_path, "mk.py",
           'import const_source_gate\nif ("MEASURE_2013" in _line):\n    pass\n')
    assert G.meta_check(p)["status"] == "PASS"


def test_dynamic_load_reuse_passes(tmp_path):
    """`spec_from_file_location` 按路径加载也算复用 —— 第一版漏认这种，
    结论碰巧 PASS（「未做扫描，无风险」）但理由是错的，下次真自建扫描也会放行。"""
    p = _w(tmp_path, "mk.py",
           '_cs = os.path.join(ROOT, "tools", "qa", "const_source_gate.py")\n'
           '_s = _ilu.spec_from_file_location("x", _cs)\n')
    r = G.meta_check(p)
    assert r["status"] == "PASS", r
    assert "同一份" in r["detail"]


def test_no_scan_at_all_passes(tmp_path):
    p = _w(tmp_path, "mk.py", "print(1)\n")
    assert G.meta_check(p)["status"] == "PASS"


def test_missing_file_is_unver(tmp_path):
    r = G.meta_check(str(tmp_path / "不存在.py"))
    assert r["status"] == "UNVER", "缺文件是「判不了」，不是「通过」"


# ── 现场：make_release 当前必须已复用 ──────────────────────
def test_current_make_release_reuses_gate():
    r = G.meta_check()
    assert r["status"] == "PASS", r
    assert "const_source_gate" in r["detail"]
    assert "同一份" in r["detail"], "理由必须写明「口径同一份」，不能只说未发现风险"
