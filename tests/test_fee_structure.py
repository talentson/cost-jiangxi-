# -*- coding: utf-8 -*-
"""费用项目组成对齐：2017 费率文件的键必须各自落到官方五大类，且五类不得有空缺。"""
from tools.engine import fee_program
from tools.engine.fee_structure import STRUCTURE, coverage


def test_2017_rates_cover_all_official_groups():
    rates = fee_program.load_rates_2017("建筑工程")
    res = coverage(list(rates.keys()))
    assert res["missing_groups"] == [], res
    assert res["unmapped_keys"] == [], res["unmapped_keys"]


def test_structure_matches_official_44():
    assert set(STRUCTURE) == {"分部分项工程费", "措施项目费", "其他项目费", "规费", "税金"}
    assert len(STRUCTURE["措施项目费"]) == 9
    assert STRUCTURE["其他项目费"] == ["暂列金额", "计日工", "总承包服务费"]
