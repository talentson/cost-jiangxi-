# -*- coding: utf-8 -*-
"""费用行标签必须来自费用文件原文，不能照一个专业写死（外援 D1，2026-11-19）。

背景（外援块 B 实测）：`pricing_cli.FEE_LABELS` 是代号死表，照建筑工程写死
（K=增值税（进项税额）／L=增值税（销项税额）／M=总造价）。但 2004 费用文件的
总键**四种**（M/L/K/I），同字母跨族含义完全不同：

    建筑工程/一般   M=总造价      K=增值税（进项税额）  L=增值税（销项税额）
    市政建筑/一般   L=工程造价    K=增值税(销项税额)
    明挖工程/一般   K=总造价

44 个组合里 38 个标签与原文不一致，其中 35 个是真错位（另 3 个只是「工程造价／总造价」同义措辞）。
判据只有一条：**表-04 每行标签必须等于 `program.steps[code].name` 原文**。

所以引擎必须把行名交出来（`PriceResult.fee_labels` / `fee_order`），让出件层不必查死表。

另：未映射专业原先抛裸 `ValueError`，CLI 只 catch `FeeProgramError`，
用户看到的是 Python 栈（外援 D2）。这里一并钉住异常类型与措辞。
"""
import pytest

from tools.engine import fee_program
from tools.engine.pricing import PriceResult, fee_labels_2008, price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project(quota_no: str = "A1-130", qty: str = "10") -> Project:
    bill = BillItem(code="040101001001", name="挖一般土方", feature="", unit="m3",
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="标签算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土石方", bills=[bill])])])


from decimal import Decimal  # noqa: E402  （放这里避免与上方 import 混淆）


# ---------------------------------------------------------------- 行名来源
def test_labels_come_from_program_text_building():
    labels, order = fee_labels_2008("建筑工程")
    assert labels["M"] == "总造价"
    assert labels["K"] == "增值税（进项税额)"
    assert labels["L"] == "增值税（销项税额)"
    assert order[0] == "A", order[:5]


def test_labels_city_family_total_key_is_L_not_M():
    """市政族总键是 L，原文名「工程造价」——死表会把它标成「增值税（销项税额）」。"""
    labels, _order = fee_labels_2008("市政建筑工程")
    assert labels["L"] == "工程造价"
    assert labels["K"] == "增值税(销项税额)"


def test_labels_rail_family_total_key_is_K():
    labels, _order = fee_labels_2008("明挖工程")
    assert labels["K"] == "总造价"


def test_labels_never_fabricated_for_every_profession():
    """44 组合全覆盖：总键那一行的行名必须与原文一致，且没有任何键是猜的。"""
    n = 0
    for tax in ("一般计税", "简易计税"):
        for prof in ("建筑工程", "装饰工程", "安装工程", "市政建筑工程", "市政安装工程",
                     "园林工程", "明挖工程", "暗挖工程", "盾构工程", "轨道工程",
                     "地铁安装工程", "桥涵工程", "轨交机械大型土石方工程",
                     "桩基工程", "金属结构制作安装工程", "混凝土、木构件制作安装工程",
                     "人工大型土石方工程", "机械大型土石方工程",
                     "市政人工大型土石方工程", "市政机械大型土石方工程"):
            try:
                prog = fee_program.load_program_2004(prof, tax)
            except fee_program.FeeProgramError:
                continue
            labels, order = fee_labels_2008(prof, tax)
            total_step = [s for s in prog.steps if s.code == prog.total_key][0]
            assert labels[prog.total_key] == total_step.name
            assert order == [s.code for s in prog.steps]
            n += 1
    assert n == 40, n


# ---------------------------------------------------------------- 结果对象
def test_price_result_carries_labels_and_order():
    res = price_project(_project(), system_id="jx-2008-2004", profession="建筑工程")
    assert isinstance(res, PriceResult)
    assert res.fee_labels == fee_labels_2008("建筑工程")[0]
    assert res.fee_order == fee_labels_2008("建筑工程")[1]
    # 交出件层用的顺序：只取这次真算出来的键，且顺序与原文一致
    usable = [k for k in res.fee_order if k in res.fee]
    assert usable[0] == "A"


def test_2013_and_2024_have_no_2004_labels():
    """别的体系不得借用 2004 的行名：空字典，让出件层回落到自己的表。"""
    res = price_project(_project("X-1"), system_id="jx-2013-2017", profession="建筑工程")
    assert res.fee_labels == {}
    assert res.fee_order == []


# ---------------------------------------------------------------- D2 异常类型
def test_unmapped_profession_raises_fee_program_error_not_valueerror():
    """CLI 只 catch FeeProgramError；抛裸 ValueError 会让用户看到 Python 栈。"""
    with pytest.raises(fee_program.FeeProgramError) as ei:
        price_project(_project(), system_id="jx-2008-2004", profession="明挖工程")
    msg = str(ei.value)
    assert "明挖工程" in msg
    assert "定额库" in msg


def test_error_message_lists_known_professions():
    """报错要能指导下一步：说清「没配映射」，而不是让人以为工程文件坏了。"""
    with pytest.raises(fee_program.FeeProgramError) as ei:
        price_project(_project(), system_id="jx-2008-2004", profession="盾构工程")
    msg = str(ei.value)
    assert "PROFESSION_LIB" in msg or "映射" in msg
    assert "建筑工程" in msg      # 列出已知可用的专业名，便于用户改
