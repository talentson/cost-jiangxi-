# -*- coding: utf-8 -*-
"""演示常量静态判据的验收用例（正例 / 反例 / 允许位）。

派工依据（Chief 2026-11-16）：`MEASURE_2013|OTHER_ITEMS` 只允许出现在
`calc_boq_poc.py`（定义与说明）、`_bak_*`、`fix_*` 里；出现在任何活代码即 FAIL。
这是防「第六处」的唯一办法——今天靠人找已经找到第四轮。

判据实现：tools/qa/const_source_gate.py
"""
import os
import sys

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WS, "tools", "qa"))

import const_source_gate as G  # noqa: E402


def _scan(tmp_path, name, text):
    p = tmp_path / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return G.scan(roots=[str(tmp_path)])


# ── 反例：活代码引用必须红 ─────────────────────────────────
def test_live_reference_fails(tmp_path):
    hits, allowed, n = _scan(tmp_path, "gen_x.py",
                             'b1 = C.money(C.MEASURE_2013["单价措施人工"])\n')
    assert len(hits) == 1, hits
    assert hits[0]["pat"] == "MEASURE_2013"
    assert hits[0]["line"] == 1
    assert allowed == []


def test_other_items_reference_fails(tmp_path):
    hits, _a, _n = _scan(tmp_path, "gen_y.py",
                         "total = sum(D(v) for _, v in engine.OTHER_ITEMS)\n")
    assert len(hits) == 1 and hits[0]["pat"] == "OTHER_ITEMS"


# ── 允许位：定义处 / 备份 / 夹具 / 注释 ──────────────────────
def test_definition_file_is_allowed(tmp_path):
    """calc_boq_poc.py 是常量定义处，必须放行（否则判据把定义本身判红）。"""
    hits, allowed, _n = _scan(tmp_path, "calc_boq_poc.py",
                              'OTHER_ITEMS = [("暂列金额", "20000")]\n')
    assert not hits, hits
    assert allowed and allowed[0]["pat"] == "OTHER_ITEMS"


def test_backup_file_is_allowed(tmp_path):
    hits, allowed, _n = _scan(tmp_path, "_bak_gen_reports.py",
                              'B1 = engine.MEASURE_2013["单价措施人工"]\n')
    assert not hits, hits
    assert allowed


def test_tests_dir_is_allowed(tmp_path):
    """tests/ 里的活代码引用放行 —— 反例夹具必须能写出这些名字才测得到。

    注意用真活代码（引号外），不能用 `x = "MEASURE_2013"`：
    字符串内的提及按判据本来就不算，那样测不到「目录放行」这条规则。
    """
    hits, allowed, _n = _scan(tmp_path, os.path.join("tests", "test_x.py"),
                              'x = C.MEASURE_2013["单价措施人工"]\n')
    assert not hits, hits
    assert allowed, "tests/ 目录未被识别为允许位"


def test_pure_comment_is_not_a_live_reference(tmp_path):
    """纯注释行属「说明」，不是活代码。"""
    hits, allowed, _n = _scan(tmp_path, "doc.py",
                              "# 这里说明 MEASURE_2013 的来历，不参与计算\n")
    assert not hits, "注释被当成活代码：%s" % hits
    assert allowed == [], "纯注释应直接跳过，不进任何一档"


def test_trailing_comment_does_not_count(tmp_path):
    """行尾注释里的提及不算——只看 `#` 之前的代码部分。"""
    hits, _a, _n = _scan(tmp_path, "gen_z.py",
                         "x = 1  # 旧写法是 C.MEASURE_2013[\"单价措施人工\"]，已废\n")
    assert not hits, "行尾注释被当成活代码：%s" % hits


# ── 现场：当前全树必须 0 处活代码引用 ──────────────────────
def test_current_tree_has_no_live_references():
    """2026-11-16 15:50 实测：引擎与文书在派工后已改完 11 处，活代码引用归 0。

    若将来又有生成器引入常量，这里会红，并给出 文件:行。
    同时断言「允许位非空」——否则可能是判据漏扫（把定义处也当透明），
    那种 0 是假绿。
    """
    hits, allowed, n = G.scan()
    assert n > 100, "扫描文件数异常：%d" % n
    assert hits == [], "活代码又出现演示常量：%s" % hits[:5]
    assert allowed, "允许位为空：判据可能漏扫（calc_boq_poc 的定义与备份脚本必须被看见）"
    allowed_files = {a["file"] for a in allowed}
    assert any("calc_boq_poc" in f for f in allowed_files), \
        "定义处未被识别为允许位：%s" % sorted(allowed_files)[:5]
