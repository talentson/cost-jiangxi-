# -*- coding: utf-8 -*-
"""工程模型：Project → Unit → Section → BillItem → QuotaItem。

口径：金额一律 Decimal；层级关系保持"清单挂多定额"（换/配比不拍平）。
Project 可绑定计价体系（system_id），但不在模型里做组价。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class QuotaItem:
    """定额子目（一条清单可挂多条）。"""

    no: str
    name: str
    unit: str
    qty: Decimal
    price: Decimal
    amount: Decimal


@dataclass(frozen=True)
class PriceComposition:
    """清单综合单价构成（单位构成，不是合价）。导入后不送入 fee_engine。"""

    labor: Decimal = Decimal("0")
    material: Decimal = Decimal("0")
    machine: Decimal = Decimal("0")
    overhead: Decimal = Decimal("0")
    profit: Decimal = Decimal("0")
    measure: Decimal = Decimal("0")
    statutory: Decimal = Decimal("0")
    vat: Decimal = Decimal("0")

    def total(self) -> Decimal:
        return (
            self.labor
            + self.material
            + self.machine
            + self.overhead
            + self.profit
            + self.measure
            + self.statutory
            + self.vat
        )


@dataclass
class SourceQuotaItem:
    """源表子目（表-04），不是本软件套法或组价结果。"""

    no: str
    name: str
    unit: str
    qty: Decimal
    price: Decimal
    amount: Decimal
    composition: PriceComposition | None = None


@dataclass
class SourceAnalysisComposition:
    """表-05 合并口径构成（人工费、材料费、机械费、管理费和利润、总价措施、规费、税金）。

    不是八项 PriceComposition，不得拆成管理费/利润或把税金写成增值税。
    """

    labor: Decimal = Decimal("0")
    material: Decimal = Decimal("0")
    machine: Decimal = Decimal("0")
    overhead_and_profit: Decimal = Decimal("0")
    measure: Decimal = Decimal("0")
    statutory: Decimal = Decimal("0")
    tax: Decimal = Decimal("0")


@dataclass
class SourceAnalysisQuota:
    """表-05 分析子目。qty 是含量，不是定额工程量。"""

    no: str
    name: str
    unit: str
    qty: Decimal
    unit_rates: SourceAnalysisComposition | None = None
    amounts: SourceAnalysisComposition | None = None


@dataclass
class SourceAnalysisMaterial:
    """表-05 材料费明细行，列名按卡片实测。"""

    name: str
    input_tax_rate: str = ""
    unit: str = ""
    qty: Decimal = Decimal("0")
    price: Decimal = Decimal("0")
    amount: Decimal = Decimal("0")
    provisional_price: Decimal = Decimal("0")
    provisional_amount: Decimal = Decimal("0")


@dataclass
class SourceAnalysis:
    """一张清单的表-05 综合单价分析卡片。源表分析，不是本软件组价结果。"""

    day_rate_labels: list[str] = field(default_factory=list)
    quotas: list[SourceAnalysisQuota] = field(default_factory=list)
    materials: list[SourceAnalysisMaterial] = field(default_factory=list)
    unit_price: Decimal | None = None


@dataclass
class BillItem:
    """清单行。"""

    code: str
    name: str
    feature: str
    unit: str
    qty: Decimal
    price: Decimal
    amount: Decimal
    quotas: list[QuotaItem] = field(default_factory=list)
    composition: PriceComposition | None = None
    source_quotas: list[SourceQuotaItem] = field(default_factory=list)
    source_analysis: SourceAnalysis | None = None


@dataclass
class Section:
    """分部。"""

    name: str
    bills: list[BillItem] = field(default_factory=list)


@dataclass
class Unit:
    """单位工程。"""

    name: str
    sections: list[Section] = field(default_factory=list)


@dataclass
class Project:
    """工程项目（可含多个单位工程）。"""

    name: str
    units: list[Unit] = field(default_factory=list)
    system_id: str | None = None
    contract_type: str | None = None
    status: str | None = None

    def total(self) -> Decimal:
        """全部清单合价之和（Decimal，不经 float）。"""
        total = Decimal("0")
        for unit in self.units:
            for section in unit.sections:
                for bill in section.bills:
                    total += bill.amount
        return total
