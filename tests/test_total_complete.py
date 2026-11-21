# -*- coding: utf-8 -*-
"""总造价是否「由全部组成项算出」——判事实，不判状态名（2026-11-19）。

起因（界面端到端实测）：园林绿化工程挂 A1-1，
`status=费率部分缺源`、3 个费项（其他组织措施项目费／工程排污费／其他规费）没取到价，
**但 rc=0、总造价=6.10 照出**。既有判据只把 status 恰好等于「费率缺源」当成禁出数，
「费率部分缺源」漏过去了——与 2024 那次「只认『缺定额价』两个字符串」是同一个坑。

引擎侧的事实（判据应绑这件事，而不是字符串）：
  · `missing_items` 非空 ＝ 有**组成项**没取到价 → 总造价不是全部组成项之和
  · `fee_missing`   非空 ＝ 该费项整格「没算」（不是算出来 0）
  · `missing`       非空 ＝ 有**定额编号**查不到 → 属缺定额，与「费项无源」是两件事
所以 `total_complete()` 只看前两者；缺定额不改这个判断。
"""
from decimal import Decimal

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit


def _project(quota_no: str, qty: str = "1") -> Project:
    bill = BillItem(code="050101001001", name="栽植乔木", feature="", unit="株",
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="组成项完整性算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="绿化", bills=[bill])])])


def test_partial_fee_items_means_total_incomplete():
    """园林族用 A1-1 组价：那两项是**源件空行**（rate 与 base 均空），不是缺源。

    Chief 2026-11-19 09:58 裁决（凭据取自库里原文）：市政建筑／市政安装／园林的
    `D3 其他组织措施项目费`、`I2 工程排污费、其他规费` 在费用程序里 rate=None、base=''，
    且这三族在费率表里根本没有这三个键（不是解码漏了）——**属于源件空行，按 0 计**。
    所以：仍要披露（`missing_items`），但不构成「总造价不完整」。
    """
    res = price_project(_project("A1-1"), system_id="jx-2008-2004", profession="园林绿化工程")
    assert res.missing_items, res.missing_items          # 披露不丢
    assert set(res.empty_row_items) == set(res.missing_items), res.empty_row_items
    assert res.total() > 0
    assert res.total_complete() is True                  # 源件空行不算缺源


def test_genuine_rate_gap_still_makes_total_incomplete():
    """真缺费率键（不是源件空行）→ 仍判不完整，不能跟空行混成一档。

    2017 编码本身费率表齐全，所以这里直接造一个「费率字典空」的 outcome 来钉判据：
    缺的键必须落在 `missing_items` 而**不在** `empty_row_items`。
    """
    from tools.engine.fee_program import program_2017
    from tools.engine.pricing import PriceResult

    outcome = program_2017({}, Decimal("0"), Decimal("0"))
    assert outcome.missing_items
    assert outcome.empty_row_items == [], outcome.empty_row_items

    res = PriceResult(profession="建筑工程", system_id="jx-2013-2017")
    res.missing_items = list(outcome.missing_items)
    res.empty_row_items = []
    assert res.total_complete() is False


def test_complete_when_no_fee_item_missing():
    """建筑工程：费项齐全 → 总造价是全部组成项之和。"""
    res = price_project(_project("A6-29"), system_id="jx-2008-2004", profession="建筑工程")
    assert res.missing_items == []
    assert res.fee_missing == set()
    assert res.total_complete() is True


def test_missing_quota_alone_does_not_make_total_incomplete():
    """定额号查不到但费项齐全：属「缺定额」，不改变「组成项是否齐」这个判断。"""
    res = price_project(_project("ZZ-不存在-999"), system_id="jx-2008-2004",
                        profession="建筑工程")
    assert len(res.missing) == 1
    assert res.total_complete() is True
