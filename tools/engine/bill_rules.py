# -*- coding: utf-8 -*-
"""清单计价规则的纯函数：完整性、不可竞争费、工程量偏差、特征不符。

不改组价公式，也不做完整过程计量。金额与比例一律 Decimal。
jx-2024-pending 的配套费用文件尚未送达；本模块只返回规范 OCR 已见名称
（安全生产措施费、增值税），全文未见「规费」，故不列入。

条名证据（2026-11-18 复测词频，改名称前先重数一遍；**路径必须写全**——
2026-11-18 发现这两个文本已从 `out\\std\\` 移入子目录，只写 `out\\std\\*.ocr.txt` 的引证会失效）：

| 文本（相对工作区） | 安全生产措施费 | 安全文明施工费 | 规费 | 增值税 | 15% |
|---|---|---|---|---|---|
| `out\\std\\ocr_2024\\建设工程工程量清单计价标准.ocr.txt` | 17 | 0 | 0 | 40 | 6 |
| `out\\std\\ocr_2013\\GB 50500-2013 建设工程工程量清单计价规范.ocr.txt` | 0 | 39 | 43 | 0 | 8 |

→ 2024 用「安全生产措施费」（正文 9.3 节），2013 用「安全文明施工费」+「规费」，
  两套名称不能互换。2024 OCR 里「规费」为 0 次，是它可以不列规费的依据，不是省略。

复现命令：`python tools\\engine\\_probe` 无须——直接用 `findstr /C:"安全生产措施费"` 或
本模块测试里的词频断言；数变了先怀疑文本换了版本，再怀疑实现。

同一分支上的已知问题（不属本模块，勿在此处修）：`fee_program.program_2024()` 的
`vat_rate` 默认 `Decimal("9")`，而 2024 标准文本里 **9%／11% 各 0 次**，且全仓
`tax_rate_status` 0 次——按计划 Global Constraints，未取得现行文件时该费率应带
`tax_rate_status="待核实"`。已报组内，归引擎侧处置。
"""
from __future__ import annotations

from decimal import Decimal

from tools.engine.system_registry import UnknownSystemError, get_system
from tools.model.project import BillItem

REQUIRED_BILL_FIELDS = ("code", "name", "feature", "unit", "qty")

_DEVIATION_THRESHOLD = Decimal("0.15")

_NON_COMPETITIVE_FEES = {
    "jx-2008-2004": ("安全文明施工费", "规费", "税金"),
    "jx-2013-2017": ("安全文明施工费", "规费", "税金"),
    "jx-2024-pending": ("安全生产措施费", "增值税"),
}

_ADJUST_ON_15 = frozenset({"jx-2013-2017", "jx-2024-pending"})


def missing_bill_fields(bill: BillItem) -> list[str]:
    """分部分项清单缺项目编码、名称、项目特征、计量单位、工程量之一即记下缺项。空字符串视为缺。"""
    missing: list[str] = []
    for field in REQUIRED_BILL_FIELDS:
        value = getattr(bill, field)
        if value is None:
            missing.append(field)
        elif isinstance(value, str) and value.strip() == "":
            missing.append(field)
    return missing


def non_competitive_fee_names(system_id: str) -> tuple[str, ...]:
    """不得当作竞争性费用进入下浮的费项名称。

    未知体系先在登记处挡下（`system_registry` 是体系存在性的唯一事实源），
    登记了却没有费项表属内部不一致 → raise KeyError，不返回空元组静默放行。
    """
    get_system(system_id)
    names = _NON_COMPETITIVE_FEES.get(system_id)
    if names is None:
        raise KeyError("体系 %s 已登记但缺不可竞争费项表，须在本模块补登" % system_id)
    return names


def qty_deviation_ratio(bill_qty: Decimal, actual_qty: Decimal) -> Decimal:
    """(实际量 - 清单量) / 清单量；清单量为 0 时 raise ValueError，不除零。"""
    if bill_qty == 0:
        raise ValueError("清单工程量为 0，不能计算工程量偏差")
    return (actual_qty - bill_qty) / bill_qty


def should_adjust_unit_price(system_id: str, bill_qty: Decimal, actual_qty: Decimal) -> bool:
    """
    jx-2013-2017 / jx-2024-pending: 绝对偏差超过 15% 为 True。
    jx-2008-2004: 规范只写「合同约定幅度」，没有合同幅度参数时返回 False，不冒用 15%。

    体系存在性一律走 `get_system()`。**不要改成查 `_NON_COMPETITIVE_FEES` 当白名单**：
    那样将来新增体系只补费项表、忘了补 `_ADJUST_ON_15` 时，本函数会静默返回 False——
    「不调价」和「体系不认识」看起来一样，是最难查的一类。
    """
    get_system(system_id)
    if system_id not in _ADJUST_ON_15:
        return False
    return abs(qty_deviation_ratio(bill_qty, actual_qty)) > _DEVIATION_THRESHOLD


def feature_mismatch(bill: BillItem, actual_feature: str) -> bool:
    """实际项目特征与清单特征去空白后不一致则为 True。不做模糊匹配。"""
    return _strip_spaces(bill.feature) != _strip_spaces(actual_feature)


def _strip_spaces(text: str) -> str:
    return "".join((text or "").split())
