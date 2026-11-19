"""清单体检：五要素 + 量价交叉（CV / 集中度 / 单项占比）。"""
from decimal import Decimal

from tools.engine.boq_check import check_items


def _it(code, name="混凝土基础", unit="m3", qty="10", feature="C30 泵送 商品砼", amount="1000"):
    return {"code": code, "name": name, "unit": unit, "qty": Decimal(qty),
            "feature": feature, "amount": Decimal(amount)}


def test_missing_feature_and_bad_code():
    rep = check_items([_it("041001001001", feature=""), _it("ABC")])
    rules = set(rep.by_rule())
    assert "C3-特征为空" in rules
    assert "C1-编码格式" in rules
    assert rep.total == 2


def test_duplicate_code_and_zero_qty():
    rep = check_items([_it("010501001001"), _it("010501001001", qty="0")])
    rules = set(rep.by_rule())
    assert "C1-编码重复" in rules
    assert "C5-工程量为零/负" in rules


def test_cv_and_single_share():
    items = [
        _it("010502001001", qty="1", amount="100"),
        _it("010502001002", qty="1", amount="300"),
        _it("010502001003", qty="1", amount="900"),
    ]
    rep = check_items(items)
    rules = rep.by_rule()
    assert "V1-同类项离散" in rules
    assert "V3-单项占比过高" in rules


def test_code_outside_standard_table_flagged():
    items = [_it("049999001001")]
    rep = check_items(items, std_codes={"010101001"})
    assert "C1-编码不在标准表" in rep.by_rule()


def test_supplement_code_not_flagged_as_nonstandard():
    """01B001 这类补充清单编码属合法补充项，不应报「不在标准表」。"""
    rep = check_items([_it("01B001")], std_codes={"010101001"})
    assert "C1-编码不在标准表" not in rep.by_rule()


def test_unit_mismatch_and_alias():
    """㎡ 与 m2 视为同一单位；t 与 m 不一致要报。"""
    items = [_it("010515001001", unit="t"), _it("010101001001", unit="m2")]
    units = {"010515001": "m", "010101001": "㎡"}
    rep = check_items(items, std_codes=None, std_units=units)
    rules = rep.by_rule()
    assert rules.get("C4-单位与标准不一致", 0) == 1, rules


def test_name_profession_hint_and_municipal_exempt():
    """01 编码配装饰名要提示；04 市政不做该检查（词表太杂易误报）。"""
    rep = check_items([_it("010101001001", name="电气配管")], std_codes=None)
    assert "C7-名称与专业疑似不符" in rep.by_rule()
    rep2 = check_items([_it("040101001001", name="拆除基层")], std_codes=None)
    assert "C7-名称与专业疑似不符" not in rep2.by_rule()
