# -*- coding: utf-8 -*-
"""计价体系登记：清单标准、定额序列、费用文件必须成套选用，禁止混用。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from tools.engine.errors import PricingError

SystemId = Literal["jx-2008-2004", "jx-2013-2004", "jx-2013-2017", "jx-2024-pending"]

class UnknownSystemError(PricingError):
    """system_id 不在登记表中。"""

    cause = "unknown_system"


class MixedSystemError(PricingError):
    """清单、定额、费用不属于同一套合法组合。

    与 `FeeProgramError` **平级**挂在 `PricingError` 下：它不是「取费程序错误」，
    但出件层应该用同一个 `except PricingError` 接住（Chief 2026-11-19 定）。
    """

    cause = "mixed_system"


@dataclass(frozen=True)
class PricingSystem:
    system_id: SystemId
    bill_standard: str
    quota_series: str
    fee_schedule: str
    fee_keys: tuple[str, ...]
    status: str
    total_key: str = "总造价"


SYSTEMS: dict[str, PricingSystem] = {
    "jx-2008-2004": PricingSystem(
        system_id="jx-2008-2004",
        bill_standard="GB50500-2008",
        quota_series="jx-2004",
        fee_schedule="jx-2004-fee",
        # 江西2004费用文件（工料法）的顶层项次：A 直接工程费／B 单价措施／C 未计价材料／
        # D 总价措施／E 价差／F 企业管理费／G 利润／H 规费／I 环保文明安全施工／J 其他费／
        # K 增值税进项税额／L 增值税销项税额／M 总造价。
        # 注意：该文件里 K 不是总造价，M 才是——总键取 M，不能沿用「K 即总造价」的旧假设。
        fee_keys=("A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M"),
        status="可用",
        total_key="M",
    ),
    "jx-2013-2004": PricingSystem(
        system_id="jx-2013-2004",
        bill_standard="GB50500-2013",
        quota_series="jx-2004",
        fee_schedule="jx-2004-fee",
        # 混合口径（2013 清单 + 2004 定额）：19#楼室外钢梯的归档注释外层写明
        # BQAccordingAs=工程量清单项目计量规范(2013-江西)、AccordingAs=…消耗量定额及统一基价表(2004)。
        # 取费仍走 2004 费用文件（A–M，总键 M），取价走 _price_2008 那条 2004 路径，
        # 不新写第三个算价函数。
        fee_keys=("A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M"),
        status="可用",
        total_key="M",
    ),
    "jx-2013-2017": PricingSystem(
        system_id="jx-2013-2017",
        bill_standard="GB50500-2013",
        quota_series="jx-2017",
        fee_schedule="jx-2017-fee",
        fee_keys=("分部分项", "措施", "其他", "规费", "税金", "总造价"),
        status="可用",
        total_key="总造价",
    ),
    "jx-2024-pending": PricingSystem(
        system_id="jx-2024-pending",
        bill_standard="GBT50500-2024",
        quota_series="",
        fee_schedule="gbt50500-2024-vat",
        fee_keys=("分部分项", "措施", "其他", "增值税", "总造价"),
        status="待核实",
        total_key="总造价",
    ),
}


def get_system(system_id: str) -> PricingSystem:
    """按 id 取登记项；未知则 raise UnknownSystemError。"""
    try:
        return SYSTEMS[system_id]
    except KeyError as exc:
        raise UnknownSystemError(
            "未知计价体系：%s。合法 id 为 %s。"
            % (system_id, "、".join(SYSTEMS))
        ) from exc


def require_system(bill_standard: str, quota_series: str, fee_schedule: str) -> PricingSystem:
    """三元组必须整套命中；否则 raise MixedSystemError，不做模糊回退。"""
    key = (bill_standard, quota_series, fee_schedule)
    for system in SYSTEMS.values():
        if (system.bill_standard, system.quota_series, system.fee_schedule) == key:
            return system
    raise MixedSystemError(
        "清单标准 %s、定额序列 %s、费用文件 %s 不是一套合法组合。"
        "合法组合为：GB50500-2008 + jx-2004 + jx-2004-fee；"
        "GB50500-2013 + jx-2017 + jx-2017-fee；"
        "GBT50500-2024 + （定额空） + gbt50500-2024-vat。"
        % (bill_standard, quota_series, fee_schedule)
    )


def system_id_from_caliber(caliber: str | None) -> str | None:
    """把既有口径字符串单向映射到 system_id；无法唯一判定则返回 None，不猜测。"""
    if not caliber:
        return None
    text = str(caliber)
    hits: list[str] = []
    # 混合口径先判：两轴同时出现时，任何单轴命中都会指向错的那一套
    if "2013" in text and "2004" in text:
        return "jx-2013-2004"
    if "2024" in text:
        hits.append("jx-2024-pending")
    if "2013" in text:
        hits.append("jx-2013-2017")
    if "2008" in text:
        hits.append("jx-2008-2004")
    if len(hits) == 1:
        return hits[0]
    return None
