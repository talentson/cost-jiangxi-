# -*- coding: utf-8 -*-
"""把表-09 抽出的清单→定额配对挂到已导入的 Project。

用量约定：
  表-09 的「数量」是每清单计量单位的含量；
  price_project 用 QuotaItem.qty 直接乘定额人材机单价，
  因此挂接时 QuotaItem.qty = 清单工程量 * 含量（均为 Decimal）。
  不编造单价或合价（price / amount 保持 0），不编造定额单位。
  对不上清单编码的配对直接跳过。

  **同一清单里同一编号可以挂多次，必须保序保留**（2026-11-19 更正）：
  源件「刷防锈漆两遍」= 同一条「红丹防锈漆一遍」挂两次；「找平+保护层」= 同一条找平层挂两次。
  原先按 `(清单, 定额编号)` 去重，把「两遍」合成「一遍」，**少算钱且不报错**——
  本件 67 对 64，差的 3 条就是这种。合并成一条再乘 2 也不行：将来若一条换算系数不同就错了。
  判据：多重集相等 `Counter((清单, 定额))` 两侧一致（tests\test_attach_duplicates.py）。

本模块不改 tools/cli.py，不读写 gld.sqlite / info_price.sqlite，
不重建 sjms_quota.sqlite。不产出审定件。
"""
from __future__ import annotations

from decimal import Decimal
from typing import Iterable

from tools.engine.extract_nas_pairs import pairs_from_book
from tools.model.project import Project, QuotaItem

Pair = tuple[str, str, str, Decimal]


def _as_dec(value) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def attach_pairs(project: Project, pairs: Iterable[Pair]) -> int:
    """按清单编码把配对挂到 BillItem.quotas。返回新挂上的定额条数。

    同一编号可挂多次（刷两遍＝两条），但**重复调用同一批不得叠加**（导入幂等）：
    按「(清单, 编号) 的目标条数」补齐，已挂够就不再加。
    """
    from collections import Counter

    bills_by_code: dict[str, list] = {}
    for unit in project.units:
        for section in unit.sections:
            for bill in section.bills:
                bills_by_code.setdefault(bill.code, []).append(bill)

    pairs = [p for p in pairs if len(p) >= 4]
    want = Counter((p[0], p[1]) for p in pairs)          # 每条 (清单, 编号) 期望挂几条

    attached = 0
    for item in pairs:
        code, no, name, hanliang = item[0], item[1], item[2], item[3]
        targets = bills_by_code.get(code) or []
        if not targets:
            continue
        qty_factor = _as_dec(hanliang)
        for bill in targets:
            have = sum(1 for q in bill.quotas if q.no == no)
            # 已经挂够（多半是重复调用）→ 不再加；否则补到目标条数
            if have >= want[(code, no)]:
                continue
            bill.quotas.append(
                QuotaItem(
                    no=no,
                    name=name,
                    unit="",
                    qty=bill.qty * qty_factor,
                    price=Decimal("0"),
                    amount=Decimal("0"),
                )
            )
            attached += 1
    return attached


def attach_from_workbook(project: Project, path: str) -> int:
    """从工作簿抽表-09 配对并挂到 project。无表-09 / 抽不出配对时返回 0，不抛错。"""
    try:
        pairs = pairs_from_book(path)
    except (FileNotFoundError, ValueError):
        return 0
    if not pairs:
        return 0
    return attach_pairs(project, pairs)
