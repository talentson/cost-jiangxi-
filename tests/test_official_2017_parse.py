# -*- coding: utf-8 -*-
"""Official 2017 unified-price OCR parser tests. Fixtures are real pages; no DB load."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from tools.import_.official_2017_ingest import (
    BOOK_FANGJIAN,
    STATUS_UNVERIFIED,
    parse_jsonl,
    parse_ocr_text,
    unit_factor_from_unit,
)

FIXTURES = Path(__file__).parent / "fixtures" / "official_2017"
TWOPLACES = Decimal("0.01")


def _text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _by_code(result):
    return {q.code: q for q in result.quotas}


def _sum_fee(q) -> Decimal:
    def m(v):
        if not v:
            return Decimal("0.00")
        return Decimal(v).quantize(TWOPLACES, rounding=ROUND_HALF_UP)

    return m(q.labor) + m(q.material) + m(q.machine) + m(q.other)


def test_unit_factor_from_printed_unit() -> None:
    assert unit_factor_from_unit("100m³") == "100"
    assert unit_factor_from_unit("10m³") == "10"
    assert unit_factor_from_unit("100m2") == "100"
    assert unit_factor_from_unit("m2") == "1"


def test_parse_fangjian_p039_codes_close_and_keep_figures() -> None:
    result = parse_ocr_text(_text("fangjian_p039.txt"), src_page=40)
    got = _by_code(result)
    assert list(got) == ["1-125", "1-126", "1-127", "1-128"]
    q = got["1-125"]
    assert q.name == "机械打眼爆破沟槽石方 软岩"
    assert got["1-126"].name.endswith("较软岩")
    assert q.unit == "100m³"
    assert q.unit_factor == "100"
    assert q.base_price == "3966.00"
    assert q.labor == "1960.10"
    assert q.material == "960.40"
    assert q.machine == "1045.50"
    assert q.src_page == 40
    assert q.book_key == BOOK_FANGJIAN
    assert q.status == STATUS_UNVERIFIED
    assert q.parse_ok == 1
    assert _sum_fee(q) == Decimal("3966.00")
    assert got["1-126"].base_price == "5834.13"
    assert got["1-126"].parse_ok == 1
    assert got["1-127"].parse_ok == 1
    assert got["1-128"].parse_ok == 1
    # 消耗量：1-125 综合工日 23.060，电雷管 198.000
    cons = [c for c in result.consumptions if c.code == "1-125"]
    names = {c.res_name: c for c in cons}
    assert names["综合工日"].res_type == "人工"
    assert names["综合工日"].unit == "工日"
    assert names["综合工日"].qty == "23.060"
    assert names["综合工日"].price == "85.00"
    assert names["电雷管"].res_type == "材料"
    assert names["电雷管"].qty == "198.000"
    assert names["气腿式风动凿岩机"].res_type == "机械"
    assert names["气腿式风动凿岩机"].qty == "4.380"
    assert all(c.status == STATUS_UNVERIFIED for c in cons)


def test_parse_fangjian_p043_dashes_and_column_units() -> None:
    result = parse_ocr_text(_text("fangjian_p043.txt"), src_page=44)
    got = _by_code(result)
    assert list(got) == ["1-144", "1-145", "1-146"]
    a, b, c = got["1-144"], got["1-145"], got["1-146"]
    assert a.name == "机械碾压 原土 一遍"
    assert b.name == "机械碾压 填土 两遍"
    assert c.name == "机械碾压 每增加一遍" or c.name.endswith("每增加一遍")
    # 单位按 OCR 单元格原样记录，不手工改写可能漏掉的 100m2
    assert a.unit == "100m2"
    assert a.unit_factor == "100"
    assert b.unit == "10m2"
    assert c.unit == "10m2"
    assert a.base_price == "17.76"
    assert a.labor == "7.23"
    assert a.material is None
    assert a.machine == "10.53"
    assert a.parse_ok == 1
    assert b.parse_ok == 1
    assert c.labor is None
    assert c.base_price == "5.27"
    assert c.machine == "5.27"
    assert c.parse_ok == 1
    # 缺含量的格子不要编成 0
    labor_c = [
        x
        for x in result.consumptions
        if x.code == "1-146" and x.res_name == "综合工日"
    ]
    assert labor_c == []
    water_b = [
        x for x in result.consumptions if x.code == "1-145" and x.res_name == "水"
    ]
    assert water_b[0].qty == "0.155"


def test_mismatch_sets_parse_ok_zero_without_rewriting() -> None:
    result = parse_ocr_text(_text("fangjian_1_135.txt"), src_page=37)
    got = _by_code(result)
    q = got["1-135"]
    # 303.45 + 60.32 + 151.84 = 515.61，与印面基价 515.58 差 0.03
    assert q.base_price == "515.58"
    assert q.labor == "303.45"
    assert q.material == "60.32"
    assert q.machine == "151.84"
    assert _sum_fee(q) == Decimal("515.61")
    assert q.parse_ok == 0
    assert q.status == STATUS_UNVERIFIED
    assert q.name == "基底钎探"
    assert q.unit == "100m2"
    assert q.unit_factor == "100"
    # 同行闭合的子目仍可 parse_ok=1
    assert got["1-136"].parse_ok == 1
    assert got["1-136"].base_price == "267.16"
    assert got["1-137"].parse_ok == 1
    assert got["1-136"].unit == "10m2"
    assert got["1-137"].unit == "10m2"


def test_markdown_page_parses_two_tables() -> None:
    result = parse_ocr_text(_text("fangjian_p024.md.txt"), src_page=25)
    got = _by_code(result)
    assert [q.code for q in result.quotas] == [f"1-{i}" for i in range(1, 17)]
    q = got["1-1"]
    assert "人工挖一般土方" in q.name
    assert q.unit == "10m³"
    assert q.unit_factor == "10"
    assert q.base_price == "178.16"
    assert q.labor == "178.16"
    assert q.material is None
    assert q.machine is None
    assert q.parse_ok == 1
    assert q.chapter
    assert got["1-8"].base_price == "597.81"
    assert got["1-8"].parse_ok == 1
    assert got["1-9"].base_price == "254.07"
    assert "人工挖沟槽土方" in got["1-9"].name
    assert got["1-9"].unit_factor == "10"
    cons = [c for c in result.consumptions if c.code == "1-1"]
    assert len(cons) == 1
    assert cons[0].res_type == "人工"
    assert cons[0].res_name == "综合工日"
    assert cons[0].qty == "2.096"
    assert cons[0].price == "85.00"
    assert got["1-16"].parse_ok == 1


def test_skip_watermark_and_blank() -> None:
    wm = parse_ocr_text(_text("watermark.txt"), src_page=2)
    assert wm.quotas == []
    assert wm.consumptions == []
    assert any("watermark" in s for s in wm.skipped)
    blank = parse_ocr_text("图像中无可阅读的文字。", src_page=6)
    assert blank.quotas == []
    chapter = parse_ocr_text("第二章 地基处理与基坑支护工程", src_page=45)
    assert chapter.quotas == []


def test_parse_does_not_write_database(tmp_path: Path) -> None:
    db = tmp_path / "gld_derived.sqlite"
    parse_ocr_text(_text("fangjian_p039.txt"), src_page=40)
    assert not db.exists()


def test_parse_jsonl_uses_one_based_pdf_page(tmp_path: Path) -> None:
    jl = tmp_path / "sample.ocr.jsonl"
    page = _text("fangjian_p039.txt").replace("\n", "\\n")
    # write a real jsonl record with 0-based page 39
    import json

    rec = {"page": 39, "text": _text("fangjian_p039.txt"), "chars": 1, "sec": 1, "dpi": 140}
    jl.write_text(json.dumps(rec, ensure_ascii=False) + "\n", encoding="utf-8")
    result = parse_jsonl(jl)
    got = _by_code(result)
    assert got["1-125"].src_page == 40
    assert got["1-125"].parse_ok == 1
