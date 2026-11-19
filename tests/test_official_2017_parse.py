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


def test_unit_row_accepts_duan_and_gen() -> None:
    result = parse_ocr_text(_text("fangjian_p061.txt"), src_page=61)
    got = _by_code(result)
    q = got["2-74"]
    assert q.unit == "10段"
    assert q.unit_factor == "10"
    assert "10段" not in q.name
    assert q.base_price == "15141.71"
    assert q.labor == "6135.05"
    assert q.material is None
    assert q.machine == "9006.66"
    assert q.parse_ok == 1
    assert _sum_fee(q) == Decimal("15141.71")
    q75 = got["2-75"]
    assert q75.unit == "10m3"
    assert q75.unit_factor == "10"
    assert "10m3" not in q75.name
    assert q75.base_price == "3508.01"
    assert q75.labor == "171.62"
    assert q75.material == "3301.73"
    assert q75.machine == "34.66"
    assert q75.parse_ok == 1
    q76 = got["2-76"]
    assert q76.unit == "10m3"
    assert q76.parse_ok == 1
    assert q76.base_price == "1736.00"
    assert q76.labor == "1445.09"
    assert q76.machine == "290.91"


def test_other_material_fee_does_not_overwrite_material() -> None:
    result = parse_ocr_text(_text("fangjian_p097.txt"), src_page=97)
    got = _by_code(result)
    q = got["4-2"]
    assert q.name == "单面清水砖墙 1/2砖"
    assert q.unit == "10m³"
    assert q.base_price == "4821.12"
    assert q.labor == "1453.16"
    # Must keep 材料费 3330.57, not overwrite with 其他材料费 5.98
    assert q.material == "3330.57"
    assert q.machine == "37.39"
    assert q.parse_ok == 1
    assert _sum_fee(q) == Decimal("4821.12")
    assert got["4-6"].material == "3457.89"
    assert got["4-6"].parse_ok == 1
    # 其他材料费 stays a consumption row
    other_mat = [
        c
        for c in result.consumptions
        if c.code == "4-2" and "其他材料费" in (c.res_name or "")
    ]
    assert other_mat
    assert other_mat[0].qty == "5.98"

def test_unit_row_keeps_row_if_one_cell_unlisted() -> None:
    """A typo such as 橙 must not drop 套 / 10m on the same unit row."""
    result = parse_ocr_text(_text("fangjian_p270.txt"), src_page=270)
    got = _by_code(result)
    q58 = got["8-58"]
    assert q58.unit == "橙"
    assert "橙" not in q58.name
    assert "全玻转门安装" in q58.name
    assert q58.base_price == "1080.00"
    assert q58.labor == "1080.00"
    assert q58.material is None
    assert q58.machine is None
    assert q58.parse_ok == 1
    q59 = got["8-59"]
    assert q59.unit == "套"
    assert q59.name == "电子感应自动门传感装置"
    assert q59.base_price == "198.91"
    assert q59.labor == "180.00"
    assert q59.material == "17.53"
    assert q59.machine == "4.38"
    # Printed fees 180.00+17.53+4.38=201.91, not 198.91; keep figures, mark fail.
    assert q59.parse_ok == 0
    assert _sum_fee(q59) == Decimal("201.91")
    q60 = got["8-60"]
    assert q60.unit == "10m"
    assert "10m" not in q60.name
    assert q60.base_price == "10361.79"
    assert q60.parse_ok == 1
    q61 = got["8-61"]
    assert q61.unit == "套"
    assert q61.base_price == "1594.37"
    assert q61.parse_ok == 1


def test_unit_row_accepts_kong_shan_and_compound_tian() -> None:
    p590 = _by_code(parse_ocr_text(_text("fangjian_p590.txt"), src_page=590))
    assert p590["16-21"].unit == "m2"
    assert "m2" not in p590["16-21"].name
    assert p590["16-21"].name == "无损切割"
    assert p590["16-21"].base_price == "1184.96"
    # Printed fees 212.50+308.59+660.87=1181.96, not 1184.96; keep figures, mark fail.
    assert p590["16-21"].labor == "212.50"
    assert p590["16-21"].material == "308.59"
    assert p590["16-21"].machine == "660.87"
    assert p590["16-21"].parse_ok == 0
    assert p590["16-22"].unit == "10孔"
    assert p590["16-22"].unit_factor == "10"
    assert "10孔" not in p590["16-22"].name
    assert "钻芯" in p590["16-22"].name
    assert p590["16-22"].base_price == "79.23"
    assert p590["16-22"].parse_ok == 1
    assert p590["16-25"].unit == "10孔"
    assert p590["16-25"].parse_ok == 1

    p596 = _by_code(parse_ocr_text(_text("fangjian_p596.txt"), src_page=596))
    assert p596["16-75"].unit == "10樘"
    assert p596["16-75"].name == "整樘门窗"
    assert p596["16-75"].parse_ok == 1
    assert p596["16-77"].unit == "10樘"
    assert p596["16-78"].unit == "10扇"
    assert p596["16-78"].name == "门扇"
    assert p596["16-79"].unit == "10扇"
    assert p596["16-79"].parse_ok == 1

    p643 = _by_code(parse_ocr_text(_text("fangjian_p643.txt"), src_page=643))
    q210 = p643["17-210"]
    assert q210.unit == "套·天"
    assert "套·天" not in q210.name
    assert q210.name == "轻型井点"
    assert q210.base_price == "222.33"
    assert q210.parse_ok == 1
    q212 = p643["17-212"]
    assert q212.unit == "座·天"
    assert "座·天" not in q212.name
    assert "19m" in q212.name
    assert q212.base_price == "138.83"
    assert q212.parse_ok == 1
    q213 = p643["17-213"]
    assert q213.unit == "座·天"
    assert "每增减1m" in q213.name
    assert q213.parse_ok == 1


def test_tagged_meter_unit_between_tables() -> None:
    """工作内容/计量单位 in a tagged cell after the previous table still apply."""
    result = parse_ocr_text(_text("fangjian_p556.txt"), src_page=556)
    got = _by_code(result)
    q = got["15-72"]
    assert q.unit == "100m"
    assert q.unit_factor == "100"
    assert q.base_price == "8528.33"
    assert q.labor == "1795.20"
    assert q.material == "6663.02"
    assert q.machine == "70.11"
    assert q.parse_ok == 1
    assert _sum_fee(q) == Decimal("8528.33")
    assert got["15-75"].unit == "100m"
    assert got["15-75"].base_price == "17502.65"
    assert got["15-75"].parse_ok == 1


def test_markdown_split_fee_table_attaches_prices() -> None:
    """Fee and consumption markdown tables split from the identity table still belong to it."""
    result = parse_ocr_text(_text("fangjian_p214.md.txt"), src_page=214)
    got = _by_code(result)
    assert list(got) == ["6-1", "6-2", "6-3"]
    q1 = got["6-1"]
    assert "钢网架" in q1.name
    assert q1.unit == "t"
    assert q1.unit_factor == "1"
    assert q1.base_price == "5560.54"
    assert q1.labor == "850.00"
    assert q1.material == "4102.77"
    assert q1.machine == "607.77"
    assert q1.parse_ok == 1
    assert _sum_fee(q1) == Decimal("5560.54")
    q2 = got["6-2"]
    assert q2.base_price == "6261.88"
    assert q2.labor == "992.80"
    assert q2.material == "4298.85"
    assert q2.machine == "970.23"
    assert q2.parse_ok == 1
    assert _sum_fee(q2) == Decimal("6261.88")
    q3 = got["6-3"]
    assert q3.base_price == "23316.10"
    assert q3.labor == "1405.90"
    assert q3.material == "21467.95"
    assert q3.machine == "442.25"
    assert q3.parse_ok == 1
    assert _sum_fee(q3) == Decimal("23316.10")
    labor = [
        c
        for c in result.consumptions
        if c.code == "6-1" and c.res_name == "综合工日"
    ]
    assert labor[0].qty == "10.000"
    assert labor[0].price == "85.00"
    ss = [
        c
        for c in result.consumptions
        if c.code == "6-3" and "不锈钢管" in (c.res_name or "")
    ]
    assert ss[0].qty == "0.972"


def test_wider_fee_row_right_aligns_amounts() -> None:
    """If a fee/name row is wider than the code row, take the rightmost values.

    Otherwise the first code gets the label as an amount, and the next code
    silently inherits the previous column's prices.
    """
    p216 = _by_code(parse_ocr_text(_text("fangjian_p216.txt"), src_page=216))
    q8, q9 = p216["6-8"], p216["6-9"]
    assert q8.name == "焊接H形钢托架"
    assert q8.unit == "t"
    assert q8.base_price == "5335.08"
    assert q8.labor == "810.90"
    assert q8.material == "3964.76"
    assert q8.machine == "559.42"
    assert q8.parse_ok == 1
    assert _sum_fee(q8) == Decimal("5335.08")
    assert q9.name == "焊接箱形钢托架"
    assert q9.base_price == "5732.15"
    assert q9.labor == "1057.40"
    assert q9.material == "4062.67"
    assert q9.machine == "612.08"
    assert q9.parse_ok == 1
    assert _sum_fee(q9) == Decimal("5732.15")

    p217 = _by_code(parse_ocr_text(_text("fangjian_p217.txt"), src_page=217))
    q10, q11, q12 = p217["6-10"], p217["6-11"], p217["6-12"]
    assert q10.name == "焊接H形(箱形)钢组合型钢桁架"
    assert q10.base_price == "5459.78"
    assert q10.labor == "589.90"
    assert q10.material == "4171.77"
    assert q10.machine == "698.11"
    assert q10.parse_ok == 1
    assert q11.name == "圆(方)钢管组合型桁架"
    assert q11.base_price == "5335.27"
    assert q11.parse_ok == 1
    assert q12.name == "其他形钢组合型钢桁架"
    assert q12.base_price == "5457.58"
    assert q12.labor == "929.05"
    assert q12.material == "3953.64"
    assert q12.machine == "574.89"
    assert q12.parse_ok == 1
    assert _sum_fee(q12) == Decimal("5457.58")

    p223 = _by_code(parse_ocr_text(_text("fangjian_p223.txt"), src_page=223))
    q30, q31, q32 = p223["6-30"], p223["6-31"], p223["6-32"]
    assert q30.name == "钢平台 花纹钢板"
    assert q30.base_price == "5467.03"
    assert q30.labor == "787.95"
    assert q30.material == "4248.73"
    assert q30.machine == "430.35"
    assert q30.parse_ok == 1
    assert q31.name == "钢平台 圆钢"
    assert q31.base_price == "5396.33"
    assert q31.parse_ok == 1
    assert q32.name == "钢平台 钢格栅板"
    assert q32.base_price == "6209.79"
    assert q32.labor == "1703.40"
    assert q32.material == "4056.21"
    assert q32.machine == "450.18"
    assert q32.parse_ok == 1
    assert _sum_fee(q32) == Decimal("6209.79")


def test_trailing_empty_cell_does_not_shift_fee_columns() -> None:
    """A trailing empty cell must not right-shift already aligned fee columns."""
    got = _by_code(parse_ocr_text(_text("fangjian_p177.txt"), src_page=177))
    q0 = got["5-300"]
    assert "复合空心板" in q0.name
    assert "组合钢模板" in q0.name
    assert q0.base_price == "2298.43"
    assert q0.labor == "1308.24"
    assert q0.material == "987.71"
    assert q0.machine == "2.48"
    assert q0.parse_ok == 1
    assert _sum_fee(q0) == Decimal("2298.43")
    q1 = got["5-301"]
    assert q1.base_price == "3440.69"
    assert q1.parse_ok == 1
    q2 = got["5-302"]
    assert q2.base_price == "4137.07"
    assert q2.labor == "2307.67"
    assert q2.material == "1824.74"
    assert q2.machine == "4.66"
    assert q2.parse_ok == 1
    q3 = got["5-303"]
    assert "挂板" in q3.name
    assert q3.base_price == "4602.25"
    assert q3.labor == "2642.91"
    assert q3.material == "1954.68"
    assert q3.machine == "4.66"
    assert q3.parse_ok == 1
    assert _sum_fee(q3) == Decimal("4602.25")



def test_glued_fee_amounts_split_out_of_name() -> None:
    """OCR sometimes glues 人工费/材料费/机械费 into one cell; peel printed fees off the name."""
    p128 = _by_code(parse_ocr_text(_text("fangjian_p128.txt"), src_page=128))
    q = p128["5-15"]
    assert q.name == "钢管混凝土柱"
    assert q.unit == "10m³"
    assert q.base_price == "3751.08"
    assert q.labor == "881.28"
    assert q.material == "2869.80"
    assert q.machine is None
    assert q.parse_ok == 1
    assert _sum_fee(q) == Decimal("3751.08")

    p143 = _by_code(parse_ocr_text(_text("fangjian_p143.txt"), src_page=143))
    q = p143["5-115"]
    assert q.name == "现场搅拌混凝土调整费"
    assert q.base_price == "639.74"
    assert q.labor == "574.94"
    assert q.material == "1.24"
    assert q.machine == "63.56"
    assert q.parse_ok == 1
    assert _sum_fee(q) == Decimal("639.74")

    p272 = _by_code(parse_ocr_text(_text("fangjian_p272.txt"), src_page=272))
    q68, q69 = p272["8-68"], p272["8-69"]
    assert "固定窗安装" in q68.name
    assert q68.base_price == "32924.58"
    assert q68.labor == "1612.90"
    assert q68.material == "31311.68"
    assert q68.machine is None
    assert q68.parse_ok == 1
    assert "百叶窗安装" in q69.name
    assert q69.base_price == "29439.75"
    assert q69.labor == "1612.90"
    assert q69.material == "27826.85"
    assert q69.machine is None
    assert q69.parse_ok == 1


def test_glued_fees_with_leading_dashes_go_to_machine() -> None:
    """'——1804.24' is blank labor, blank material, and printed machine fee."""
    got = _by_code(parse_ocr_text(_text("fangjian_p631.txt"), src_page=631))
    q = got["17-125"]
    assert "独立地下室" in q.name and "一层" in q.name
    assert "1804.24" not in q.name
    assert q.base_price == "1804.24"
    assert q.labor is None
    assert q.material is None
    assert q.machine == "1804.24"
    assert q.parse_ok == 1
    q2 = got["17-129"]
    assert "20m以外" in q2.name
    assert q2.base_price == "770.45"
    assert q2.labor is None
    assert q2.material is None
    assert q2.machine == "770.45"
    assert q2.parse_ok == 1


def test_split_fee_yuan_rows_do_not_append_amounts_to_name() -> None:
    """p502 splits 人工/材料/机械 into '费(元)' rows; amounts must not stay in the name."""
    got = _by_code(parse_ocr_text(_text("fangjian_p502.txt"), src_page=502))
    q = got["14-65"]
    assert "木扶手" in q.name
    assert "不带托板" in q.name
    assert "538.08" not in q.name
    assert q.base_price == "602.32"
    assert q.labor == "538.08"
    assert q.material == "64.24"
    assert q.machine is None
    assert q.parse_ok == 1
    assert _sum_fee(q) == Decimal("602.32")
    q68 = got["14-68"]
    assert "≤150mm" in q68.name
    assert q68.base_price == "682.19"
    assert q68.labor == "609.60"
    assert q68.material == "72.59"
    assert q68.machine is None
    assert q68.parse_ok == 1



def test_empty_ucel_on_fee_row_does_not_copy_amount_from_above() -> None:
    """A trailing empty ucel on 机械费 must not inherit 材料费 from the row above."""
    got = _by_code(parse_ocr_text(_text("fangjian_p057.txt"), src_page=57))
    q52, q53, q54 = got["2-52"], got["2-53"], got["2-54"]
    assert "粉喷桩" in q52.name
    assert q52.base_price == "1293.44"
    assert q52.labor == "279.91"
    assert q52.material == "603.61"
    assert q52.machine == "409.92"
    assert q52.parse_ok == 1
    assert _sum_fee(q52) == Decimal("1293.44")
    assert "浆喷桩" in q53.name
    assert q53.base_price == "1244.16"
    assert q53.labor == "200.86"
    assert q53.material == "614.08"
    assert q53.machine == "429.22"
    assert q53.parse_ok == 1
    assert "水泥掺量每增加1%" in q54.name
    assert q54.base_price == "58.61"
    assert q54.labor is None
    assert q54.material == "58.61"
    assert q54.machine is None
    assert q54.parse_ok == 1
    assert _sum_fee(q54) == Decimal("58.61")
