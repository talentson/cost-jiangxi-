# -*- coding: utf-8 -*-
"""把表-09 抽出的清单→定额配对挂到已导入的 Project。

用量约定：
  表-09 的「数量」是每清单计量单位的含量；
  price_project 用 QuotaItem.qty 直接乘定额人材机单价，
  因此挂接时 QuotaItem.qty = 清单工程量 * 含量（均为 Decimal）。
  不编造单价或合价（price / amount 保持 0），不编造定额单位。
  对不上清单编码的配对直接跳过；同一清单同一定额编号不重复挂。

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
    """按清单编码把配对挂到 BillItem.quotas。返回新挂上的定额条数。"""
    bills_by_code: dict[str, list] = {}
    for unit in project.units:
        for section in unit.sections:
            for bill in section.bills:
                bills_by_code.setdefault(bill.code, []).append(bill)

    attached = 0
    for item in pairs:
        if len(item) < 4:
            continue
        code, no, name, hanliang = item[0], item[1], item[2], item[3]
        targets = bills_by_code.get(code) or []
        if not targets:
            continue
        qty_factor = _as_dec(hanliang)
        for bill in targets:
            if any(quota.no == no for quota in bill.quotas):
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
