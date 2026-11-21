# -*- coding: utf-8 -*-
"""同一清单里同一编号挂两次是**正当做法**，不得去重（外援 2026-11-19 查证）。

源件三例（项目特征写明工序两遍/两道）：
    010604002001 钢吊车梁  特征「刷防锈漆两遍」  ← B5-259 是「红丹防锈漆一遍」→ 挂两次=两遍
    010606008001 钢梯      同上
    010701001001 瓦屋面    特征「找平 + 保护层」 ← B1-1 是「水泥砂浆找平层」→ 挂两次=两道

我们按 `(清单, 定额编号)` 去重，把「两遍」合成「一遍」、把「两道」合成「一道」——
**少算钱、不报错**，属业务规则错误（不是数据缺失）。本件 67 对 64，差 3 条。

判据：多重集相等 —— `Counter((清单, 定额))` 两侧必须一致。
"""
from decimal import Decimal

from tools.engine.attach_quotas import attach_pairs
from tools.model.project import BillItem, Project, Section, Unit


def _project(bill_qty: str = "10") -> Project:
    bill = BillItem(code="010604002001", name="钢吊车梁", feature="刷防锈漆两遍",
                    unit="t", qty=Decimal(bill_qty), price=Decimal("0"), amount=Decimal("0"))
    return Project(name="重复挂接算例",
                   units=[Unit(name="单位工程",
                               sections=[Section(name="钢结构", bills=[bill])])])


def test_same_quota_twice_is_preserved():
    """同一清单同一定额挂两次 → 必须保留两条（刷两遍≠刷一遍）。"""
    proj = _project("10")
    pairs = [("010604002001", "B5-259", "红丹防锈漆一遍", Decimal("1")),
             ("010604002001", "B5-259", "红丹防锈漆一遍", Decimal("1"))]
    n = attach_pairs(proj, pairs)
    quotas = proj.units[0].sections[0].bills[0].quotas
    assert n == 2, n
    assert len(quotas) == 2, [q.no for q in quotas]
    assert [q.no for q in quotas] == ["B5-259", "B5-259"]
    # 每条各按含量算：10 × 1 = 10
    assert all(q.qty == Decimal("10") for q in quotas)


def test_multiset_matches_source():
    """多重集判据：源件几条，挂上就几条（本件 67 对 64 就是这条红了）。"""
    from collections import Counter

    proj = _project("2")
    pairs = [
        ("010604002001", "B5-259", "红丹防锈漆一遍", Decimal("1")),
        ("010604002001", "B5-259", "红丹防锈漆一遍", Decimal("1")),
        ("010604002001", "B5-260", "红丹防锈漆增一遍", Decimal("0.5")),
    ]
    attach_pairs(proj, pairs)
    got = Counter((b.code, q.no) for b in proj.units[0].sections[0].bills
                  for q in b.quotas)
    want = Counter((c, no) for c, no, _n, _h in pairs)
    assert got == want, (got, want)


def test_different_quota_still_appended():
    proj = _project("1")
    attach_pairs(proj, [("010604002001", "B5-259", "a", Decimal("1")),
                        ("010604002001", "B5-260", "b", Decimal("1"))])
    assert len(proj.units[0].sections[0].bills[0].quotas) == 2
