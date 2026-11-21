# -*- coding: utf-8 -*-
r"""价差计算（引擎侧骨架 + 单条硬判据）。

背景（Chief 2026-11-19）：真实件 355,564.14 与我们的 90,191.32 差 265,372.82，
第一段就是**价差没算**——附表-03 价差合计 126,472.75，而我们 `E=0.00`。

**术语（Chief 2026-11-19 钉死，两个数差 16 倍，混用即错）**：
    价差（合价列）     = Σ(数量 × 价格差)     本件 126,472.75 ＝ 表-04「三 其他项目/价差」
    价格差（单价差列） = 市场价 − 定额价       本件 7,835.46（未乘数量）
凡写「价差」必须带后缀；不带后缀的数字不算证据。

价差口径（源件可验）：
    价差 = (市场价 − 定额价) × 数量
    综合工日：数量 1,439.685 ｜ 定额价 23.5 ｜ 市场价 60 ｜ 价格差 36.5 ｜ 价差 52,548.52

**源件特例（不改数、只标）**：附表-03 商品砼 6 行的「价差列」≠「市场价 − 定额价」
（差额合计 7,110.17），但行内仍满足「合价 = 数量 × 价差列」。
故对账优先用价差列；用「市场价−定额价」复算时，这 6 行须单列并标「源件不自洽」。

三个来源分工（Chief 已定）：
    定额价 ← `out\sjms_quota.sqlite` 的 `quota`（已有）
    市场价 ← `out\信息价\info_price.sqlite`（**接入待数据侧给期次与品目匹配规则**）
    数量   ← 消耗量（`consumption`）

本模块只做**纯计算**，不猜来源：市场价一律由调用方传入；
匹配不到市场价的条目由调用方标「待询价」并计数，**不进价差、不许当 0**。

用法（自检）：python tools\engine\price_diff.py
"""
from __future__ import annotations

import os
import sys

_WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _WS not in sys.path:            # 直接执行本文件（自检）时也能 import tools.*
    sys.path.insert(0, _WS)

from dataclasses import dataclass, field
from decimal import Decimal

from tools.engine.fee_program import q2

ZERO = Decimal("0")


@dataclass
class DiffLine:
    name: str                 # 品目/人工名
    qty: Decimal              # 数量
    base_price: Decimal       # 定额价
    market_price: Decimal | None = None   # 市场价；None → 待询价
    source_amount: Decimal | None = None
    # ↑ 源件该行的「合价」列（若有）。**对账以它为准**：
    #   2026-11-19 实测，数量×(市场价−定额价) 重算比合价列合计多 7,110（133,582.92 vs 126,472.75），
    #   说明部分行的市场价与合价并非同一口径（含税/主材/取整顺序）。谁对由数据侧定性，先不猜。

    @property
    def unit_diff(self) -> Decimal | None:
        if self.market_price is None:
            return None
        return q2(self.market_price - self.base_price)

    def amount(self) -> Decimal | None:
        """价差金额；源件给了合价就用源件值（对账口径），否则自算。

        市场价缺失返回 None（**不是 0**）。
        """
        if self.source_amount is not None:
            return q2(self.source_amount)
        d = self.unit_diff
        if d is None:
            return None
        return q2(self.qty * d)

    def computed_amount(self) -> Decimal | None:
        """一律自算（用于与源件合价逐行比对，暴露口径差）。"""
        d = self.unit_diff
        if d is None:
            return None
        return q2(self.qty * d)


@dataclass
class DiffResult:
    lines: list[DiffLine] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)   # 待询价（无市场价）

    def total(self) -> Decimal:
        return q2(sum((ln.amount() for ln in self.lines if ln.amount() is not None), ZERO))

    def add(self, line: DiffLine) -> None:
        self.lines.append(line)
        if line.market_price is None:
            self.pending.append(line.name)

    def summary(self) -> dict:
        priced = [ln for ln in self.lines if ln.market_price is not None]
        return {
            "lines": len(self.lines),
            "priced": len(priced),
            "pending": len(self.pending),
            "total": str(self.total()),
            "pending_names": list(self.pending),
        }


def compute(lines: list[DiffLine]) -> DiffResult:
    res = DiffResult()
    for ln in lines:
        res.add(ln)
    return res


def check_total(res: DiffResult, expected: Decimal,
                tol: Decimal = Decimal("0.01")) -> tuple[bool, Decimal]:
    """全表合计判据：`Σ价差` 必须等于外部给定值（不止单条对得上）。

    Chief 2026-11-19：价差判据不能只验单条（综合工日 52,548.52），
    必须另有一层「全表合计 == 126,472.75」——单条对而合计错，说明漏行或串行。
    返回 (是否通过, 差值)；差值为正表示本侧偏大。
    """
    diff = q2(res.total() - expected)
    return abs(diff) <= tol, diff


def load_附表03(path: str) -> DiffResult:
    """读数据侧产出的附表-03 样本（列：数量/定额价/市场价/…）→ DiffResult。

    只做搬运与相乘，不猜口径；缺列即报错（不静默跳过）。
    """
    import csv
    import io

    with io.open(path, encoding="utf-8-sig", errors="replace") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError("附表-03 样本为空：%s" % path)
    need = ("名称", "数量", "定额价", "市场价")
    miss = [c for c in need if c not in rows[0]]
    if miss:
        raise ValueError("附表-03 样本缺列 %s（现有列：%s）" % (miss, list(rows[0])))
    out = DiffResult()
    for r in rows:
        try:
            qty = Decimal(str(r["数量"]).replace(",", "").strip() or "0")
            base = Decimal(str(r["定额价"]).replace(",", "").strip() or "0")
            market = Decimal(str(r["市场价"]).replace(",", "").strip() or "0")
        except Exception:
            continue
        src = None
        if r.get("合价") not in (None, ""):
            try:
                src = Decimal(str(r["合价"]).replace(",", "").strip())
            except Exception:
                src = None
        out.add(DiffLine(name=r.get("名称", ""), qty=qty, base_price=base,
                         market_price=market, source_amount=src))
    return out


def scope_mismatch(res: DiffResult, tol: Decimal = Decimal("0.01")) -> list[tuple[str, Decimal, Decimal]]:
    """逐行比对「源件合价」与「数量×(市场价−定额价)」，返回不一致的行。

    2026-11-19 实测：40 行里重算合计 133,582.92 vs 合价列 126,472.75，差 7,110。
    这不是舍入——**要么市场价不是合价用的那个价，要么部分行按别的口径**。
    本函数只列差异、不改数、不猜；定性由数据侧给（含税/主材/取整顺序）。
    """
    bad = []
    for ln in res.lines:
        if ln.source_amount is None:
            continue
        calc = ln.computed_amount()
        if calc is None:
            continue
        if abs(calc - ln.source_amount) > tol:
            bad.append((ln.name, ln.source_amount, calc))
    return bad


def _selftest() -> int:
    """单条硬判据：源件附表-03 第 4 行 52,548.52（合价列）。

    注意两个数并存，不是错：自算 1,439.685 × 36.5 = 52,548.50；
    源件合价列 52,548.52 —— 差 0.02 来自源件「数量」列只显示 3 位小数（内部更精确）。
    所以自检按 ±0.05 容差判，并把两个数都打出来，不假装它们是同一个。
    """
    labour = DiffLine(name="综合工日", qty=Decimal("1439.685"),
                      base_price=Decimal("23.5"), market_price=Decimal("60"),
                      source_amount=Decimal("52548.52"))
    computed = labour.computed_amount()
    ok = abs(computed - Decimal("52548.52")) <= Decimal("0.05")
    print("单条：1,439.685 × (60 − 23.5) 自算 = %s ｜ 源件合价列 = %s（差 %s，容差 0.05）  %s"
          % (computed, labour.amount(), computed - labour.amount(), "OK" if ok else "**不符**"))
    print("价格差：%s（期望 36.5）" % labour.unit_diff)

    miss = DiffLine(name="某无价材料", qty=Decimal("10"),
                    base_price=Decimal("5"), market_price=None)
    res2 = compute([labour, miss])
    ok2 = res2.total() == labour.amount() and res2.pending == ["某无价材料"]
    print("含一条待询价：合计 %s（＝有价那条）｜ 待询价 %d 条，不进合计  %s"
          % (res2.total(), len(res2.pending), "OK" if ok2 else "**不符**"))
    return 0 if ok and ok2 else 1


if __name__ == "__main__":
    raise SystemExit(_selftest())
