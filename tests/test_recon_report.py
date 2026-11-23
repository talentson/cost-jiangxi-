# -*- coding: utf-8 -*-
"""Task 8：基线报告单测（先红后绿）。

覆盖 brief Step 1 指定的六节断言，以及「缺失值写未取到 / 缺口行带责任方」两条硬约束。
"""
PARTIES = ("数据侧", "引擎", "界面", "用户")


def test_report_has_required_sections():
    from tools.qa.recon.report import render
    txt = render({"env": {}, "m1": {}, "m2": {}, "m3": {}}, [])
    for h in ("## 环境", "## 语料", "## M1 定额覆盖", "## M2 2017 覆盖", "## M3 L1 基线", "## 缺口与下一步"):
        assert h in txt


def test_missing_metrics_render_weizhidao_and_gap_parties():
    """缺失数字必须写「未取到」；缺口节每条都必须有责任方 + 下一步动作。"""
    from tools.qa.recon.report import render
    txt = render({}, None)
    assert "未取到" in txt

    body = txt.split("## 缺口与下一步", 1)[1]
    gap_lines = [ln for ln in body.splitlines() if ln.strip().startswith(("-", "*"))]
    assert gap_lines
    for ln in gap_lines:
        assert any(p in ln for p in PARTIES), ln                  # 每条必须有责任方标记

    # 无带价书时不得伪造 2017 金额精度
    assert "2017 金额精度未开工（缺带价书）" in txt

    # M3 comparable 必须同时给出 count 与占 total 的比例，不能只报 ±0.01 命中率
    txt2 = render({"m3": {"total": 10, "comparable": 3}}, [])
    m3 = txt2.split("## M3 L1 基线", 1)[1].split("## 缺口与下一步", 1)[0]
    assert "3" in m3 and "%" in m3


def test_m3_diff_notes_override_and_builtin_fallback():
    """m3.diff_notes 覆盖内置抽样；缺省时仍出三条已核实 spot-check。"""
    from tools.qa.recon.report import render

    custom = render({"m3": {"diff": 1, "diff_notes": ["CUSTOM-NOTE"]}}, [])
    section = custom.split("## M3 L1 基线", 1)[1].split("## 缺口与下一步", 1)[0]
    assert "CUSTOM-NOTE" in section
    for builtin in ("A4-445", "A10-107", "A10-206"):
        assert builtin not in section                     # 覆盖时不混入内置抽样

    default = render({"m3": {"diff": 1}}, [])
    section = default.split("## M3 L1 基线", 1)[1].split("## 缺口与下一步", 1)[0]
    for builtin in ("A4-445", "A10-107", "A10-206"):
        assert builtin in section                         # 缺省时三条内置抽样齐全


def test_excluded_counts_are_derived_from_tsv(tmp_path):
    """排除计数必须来自 excluded.tsv 实测，不硬编码 91/92/216。"""
    from tools.qa.recon.report import read_excluded_stats, render

    tsv = tmp_path / "excluded.tsv"
    tsv.write_text(
        "book_id\tpath\texclude_reason\tsuperseded_by\n"
        "a\ta.xlsx\tsuperseded\tb\n"
        "b\tb.xlsx\tsuperseded\tc\n"
        "c\tc.xlsx\tpriced=0\t\n",
        encoding="utf-8",
    )
    stats = read_excluded_stats(str(tsv))
    assert stats["total"] == 3
    assert stats["superseded"] == 2

    txt = render({}, [], excluded=stats)
    corpus = txt.split("## 语料", 1)[1].split("## M1 定额覆盖", 1)[0]
    assert "superseded 2" in corpus
    assert "3 行" in corpus

