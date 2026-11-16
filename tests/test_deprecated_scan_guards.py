# -*- coding: utf-8 -*-
"""作废值扫描器的「门禁把自己判绿」回归用例。

派工依据（Chief 2026-11-16）：把「无替代值 alt=None」与「refs=() 会匹配任意串」固化成用例，
这类坑属「门禁自己写错」，不是数据错。今天已有三次同类（abs()>=0、refs=()、up.金额当合价）。

另附我自己的一个 bug 回归：HISTORIC_DIR 第一版写 `demo_run_\\d+`，
漏了 `20261109_115617` 里的下划线，历史目录整批判成残留（222 → 应为 41）。
"""
import importlib.util
import os
import sys

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCANNER = os.path.join(WS, "tools", "real", "check_deprecated_values.py")


def _mod():
    spec = importlib.util.spec_from_file_location("_dep_scan", SCANNER)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


M = _mod()


# ── ① 无替代值必须 alt=None，不能是空正则 ───────────────────
def test_no_alt_entries_get_none_not_empty_regex():
    """`refs=()` 的条目（编造值那两条）必须 alt=None。

    若写成 re.compile("")，空正则匹配任何字符串 → 每行都判「新旧并列」→ 所有残留被放行。
    这是「门禁把自己判绿」的典型形态。
    """
    cur, missing, _ = M.load_current()
    assert not missing, "权威源缺键：%s" % missing
    table = M.build_table(cur)
    no_alt = [t for t in table if t[4] == ()]
    assert no_alt, "词表里应有无替代值的条目（编造值）"
    for rx, alt, _ctx, why, refs, pat in no_alt:
        assert alt is None, "%s 的替代值正则应为 None，实得 %r" % (why, alt)
        # 反向证明：空正则会匹配任意串
        import re
        assert re.compile("").search("任何字符串") is not None, "空正则确实匹配一切（故不可用）"


def test_fabricated_value_is_hit_not_excused(tmp_path):
    """含编造值的普通文件 → 必须判 hit（alt=None 不放行）。"""
    f = tmp_path / "report.md"
    f.write_text("送审总造价 140,092.10 元\n", encoding="utf-8")
    cur, _missing, _ = M.load_current()
    hits, archived, dated, _dropped = M.scan([str(tmp_path)], cur, ws=str(tmp_path))
    assert len(hits) == 1, "编造值未被判残留：%s / %s" % (hits, archived)
    assert "编造 total" in hits[0]["说明"]
    assert dated == []


# ── ② 有替代值的条目仍能识别「新旧并列」─────────────────────
def test_alt_still_matches_current_value(tmp_path):
    """9/74 那一档：同行写了现行 11/74 → 判「新旧并列」放行，不能反过来咬真并列。"""
    f = tmp_path / "ok.md"
    f.write_text("命中 9/74（旧）与 11/74（现行）并列\n", encoding="utf-8")
    cur, _m, _ = M.load_current()
    hits, archived, _d, _x = M.scan([str(tmp_path)], cur, ws=str(tmp_path))
    assert not hits, "真并列被误判为残留：%s" % hits
    assert archived and archived[0]["新旧并列"] is True


# ── ③ HISTORIC_DIR 必须匹配带下划线的时间戳目录 ──────────────
def test_historic_dir_matches_underscore_timestamp(tmp_path):
    """`demo_run_20261109_115617` 属历史运行目录 → 归 dated 档，不重写、不计残留。"""
    d = tmp_path / "demo_run_20261109_115617" / "out"
    d.mkdir(parents=True)
    (d / "电子标书.xml").write_text("总造价 140,092.10\n", encoding="utf-8")
    cur, _m, _ = M.load_current()
    hits, _arch, dated, _x = M.scan([str(tmp_path)], cur, ws=str(tmp_path))
    assert not hits, "历史运行目录被判残留：%s" % hits
    assert dated, "历史运行目录应进归档档（处置=归档/标已废，不重写）"
    assert dated[0]["历史运行目录"] is True


def test_non_historic_dir_still_hits(tmp_path):
    """反向：不是 demo_run_* 的目录照样判残留（归档档不能张成一张大网）。"""
    d = tmp_path / "demo_project" / "out"
    d.mkdir(parents=True)
    (d / "电子标书.xml").write_text("总造价 140,092.10\n", encoding="utf-8")
    cur, _m, _ = M.load_current()
    hits, _a, dated, _x = M.scan([str(tmp_path)], cur, ws=str(tmp_path))
    assert hits, "普通目录被误放行"
    assert not dated
