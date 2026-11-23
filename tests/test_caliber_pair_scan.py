# -*- coding: utf-8 -*-
"""跨组金额配对扫描器（T-20261123-001 的防回归门禁）。

背景：同一本 19#楼有三组各自闭合的数，跨组拼对会被当成「互相打脸」。
扫描器只抓「同一配对单元里把库内基价的 A 与接人工后的总价/人工配在一起」，
不抓正常的分组并列与否定句。
"""
from pathlib import Path


def _scan(text: str, where: str = "mem"):
    from tools.qa.caliber_pair_scan import scan_text
    return scan_text(text, where=where)


def test_scan_detects_mixed_pair_in_one_line():
    hits = _scan("A=5,246.48 / total=8,634.87")
    assert len(hits) == 1, hits
    assert hits[0]["first"] == "5246.48" and hits[0]["second"] == "8634.87"


def test_scan_detects_mixed_labor_pair():
    hits = _scan("A=5,246.48、labor=2,027.52")
    assert len(hits) == 1, hits


def test_scan_allows_two_closed_groups_on_one_line():
    text = "A=5,246.48/总价=6,938.11 与 A=6,529.52/总价=8,634.87"
    assert _scan(text) == []


def test_scan_allows_negative_sentence():
    assert _scan("5,246.48 与 8,634.87 不是同一对") == []
    assert _scan("不得把 5,246.48 与 8,634.87 写成一对") == []


def test_scan_allows_plain_listing_without_field_context():
    assert _scan("三组锚：5,246.48、8,634.87、6,938.11") == []


def test_repo_is_clean():
    from tools.qa.caliber_pair_scan import scan_paths
    hits = scan_paths([Path("tests"), Path("docs"), Path("tools"), Path("06-使用与界面.md")])
    assert hits == [], "\n".join("%s:%d %s+%s" % (h["where"], h["line"], h["first"], h["second"])
                                 for h in hits)


def test_cli_exit_codes(tmp_path):
    from tools.qa.caliber_pair_scan import main
    bad = tmp_path / "bad.md"
    bad.write_text("A=5,246.48/total=8,634.87\n", encoding="utf-8")
    assert main(["--root", str(tmp_path)]) == 1
    bad.write_text("A=5,246.48/total=6,938.11\n", encoding="utf-8")
    assert main(["--root", str(tmp_path)]) == 0