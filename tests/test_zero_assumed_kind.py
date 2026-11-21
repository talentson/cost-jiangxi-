# -*- coding: utf-8 -*-
"""zero_assumed 必须分两类：工程级参数（0 合法）／进项税额未取到（要披露）。

Chief 2026-11-19 派：园林 rc=0、能出件，但 7 个公式变量取 0，要定性。

从 2004 费用程序原文取到的语义（`out\取费程序_江西2004.csv` 的 base_remark）：

    CLJXSJ/ZCJXSJ/SBJXSJ  材料/主材/设备进项税额   → 只出现在 J1（进项税额·材料费）
    JXJXSJ                机械进项税额             → 只出现在 J2
    RCJJC / RGJC          人材机价差 / 人工价差     → G / G1，未做价差时本就为 0
    FBF_ZJF               分包费_直接费            → 只作扣减项，未分包时 0 合法
    GJXM_CLF              估价项目_材料费          → 只作扣减项，无估价项目时 0 合法
    SJZJ                  砂浆增减                → 只作扣减项，无砂浆增减时 0 合法

两类后果完全不同：
  · 工程参数取 0：本来就没有这些费用，金额正确；
  · 进项税额取 0：**少扣进项 → 销项税额与总造价偏高**（材料为主的工程影响显著），
    但 rc=0、状态「可用」、不报错——正是今天反复要防的「看起来正常的数」。
"""
from decimal import Decimal

from tools.engine.pricing import classify_zero_assumed, price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project(quota_no: str, qty: str = "1") -> Project:
    bill = BillItem(code="010101001001", name="示例", feature="", unit="t",
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="零假设算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="土建", bills=[bill])])])


def test_tax_inputs_are_classified_as_missing_not_as_engine_params():
    kinds = classify_zero_assumed(
        ["CLJXSJ", "ZCJXSJ", "SBJXSJ", "JXJXSJ", "RCJJC", "RGJC", "FBF_ZJF",
         "GJXM_CLF", "SJZJ"])
    for name in ("CLJXSJ", "ZCJXSJ", "SBJXSJ", "JXJXSJ"):
        assert kinds[name] == "进项税额未取到", (name, kinds[name])
    for name in ("RCJJC", "RGJC", "FBF_ZJF", "GJXM_CLF", "SJZJ"):
        assert kinds[name] == "工程参数", (name, kinds[name])


def test_building_case_exposes_tax_input_missing():
    """建筑工程材料为主（A6-29 材料 3925.71），进项未计 → 必须能被上层看见。"""
    res = price_project(_project("A6-29"), system_id="jx-2008-2004", profession="建筑工程")
    assert res.tax_input_missing, res.zero_assumed
    assert set(res.tax_input_missing) == {"CLJXSJ", "ZCJXSJ", "SBJXSJ", "JXJXSJ"}
    assert res.fee["J"] == Decimal("0.00"), "进项税额确实没算"
    assert res.zero_assumed_kind["RCJJC"] == "工程参数"


def test_park_case_has_no_estimating_or_mortar_vars():
    """园林程序不引用 GJXM_CLF / SJZJ，所以它的 7 个变量都是这两类中的一种。"""
    res = price_project(_project("A1-1"), system_id="jx-2008-2004",
                        profession="园林绿化工程")
    kinds = res.zero_assumed_kind
    assert "GJXM_CLF" not in kinds and "SJZJ" not in kinds
    assert set(res.tax_input_missing) == {"CLJXSJ", "ZCJXSJ", "SBJXSJ", "JXJXSJ"}
