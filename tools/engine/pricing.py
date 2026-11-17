# -*- coding: utf-8 -*-
"""2004 基价法计价引擎：定额基价 → 人材机 → 措施/管理/利润/规费/税金 → 总造价。

数据源：
  - 定额：`out/sjms_quota.sqlite` 表 `quota`（库=专业库，编号=定额编号）
  - 费率：`out/rates_2017.json`（官方 2017 费用定额费率表 T01–T04，按专业）
口径：
  - 基价法（定额基价已含人材机），不做市场价替换；
  - 一律 Decimal，两位小数四舍五入；
  - 先查当前专业库，再查 PROFESSION_LIB 中其余已有专业库（如装饰定额 zs2005）；
  - 仍查不到的定额记账到 `PriceResult.missing`，不静默当 0。
"""
from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

from tools.model.project import Project

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
RATES = os.path.join(WS, "out", "rates_2017.json")
D0 = Decimal("0.01")

PROFESSION_LIB = {
    "建筑工程": "tj2005",
    "装饰工程": "zs2005",
    "安装工程": "az2005",
    "市政建筑工程": "sz2006",
    "市政安装工程": "sz2006",
    "园林绿化工程": "yl2006",
}


def q2(x: Decimal) -> Decimal:
    return Decimal(x).quantize(D0, rounding=ROUND_HALF_UP)


def _num(x) -> Decimal:
    try:
        return Decimal(str(x).replace(",", "").strip())
    except Exception:
        return Decimal("0")


@dataclass
class PriceResult:
    profession: str
    fee: dict[str, Decimal] = field(default_factory=dict)
    missing: list[tuple[str, str]] = field(default_factory=list)
    bills: int = 0

    def check(self) -> Decimal:
        """恒等式：K − Σ(A..H + J)，应为 0.00。"""
        total = sum(
            (self.fee[k] for k in ("A", "B", "C", "E", "F", "G", "H", "J")),
            Decimal("0"),
        )
        return self.fee["K"] - total


def load_rates(profession: str) -> dict[str, Decimal]:
    data = json.load(open(RATES, encoding="utf-8"))
    raw = data["professions"].get(profession)
    if raw is None:
        raise ValueError(f"费率表里没有专业：{profession}")
    keys = ("安全文明环保费", "临时设施费", "其他总价措施费", "企业管理费",
            "附加税_市区", "利润", "社会保险费", "住房公积金", "工程排污费")
    rates = {k: _num(raw.get(k) or 0) for k in keys}
    rates["税金"] = _num(data.get("税金_一般计税", 9))
    return rates


def _lookup_quota(con: sqlite3.Connection, lib: str, no: str):
    return con.execute(
        'SELECT "基价","人工费","材料费","机械费" FROM quota WHERE 库=? AND 编号=? LIMIT 1',
        (lib, no),
    ).fetchone()


def _fallback_libs(primary: str) -> list[str]:
    """主专业库优先，再查 PROFESSION_LIB 中其余已映射专业库（去重、保序）。"""
    libs: list[str] = []
    for lib in (primary, *PROFESSION_LIB.values()):
        if lib and lib not in libs:
            libs.append(lib)
    return libs


def _lookup_quota_with_fallback(con: sqlite3.Connection, primary_lib: str, no: str):
    for lib in _fallback_libs(primary_lib):
        row = _lookup_quota(con, lib, no)
        if row is not None:
            return row
    return None


def price_project(project: Project, profession: str = "建筑工程", db_path: str | None = None) -> PriceResult:
    """按 2004 定额基价法计价；清单须已挂 QuotaItem（含编号与数量）。"""
    lib = PROFESSION_LIB.get(profession)
    if lib is None:
        raise ValueError(f"专业未映射到定额库：{profession}")
    rates = load_rates(profession)
    result = PriceResult(profession=profession)

    con = sqlite3.connect(f"file:{db_path or DB}?mode=ro", uri=True)
    try:
        A = B = C = Decimal("0")
        for unit in project.units:
            for section in unit.sections:
                for bill in section.bills:
                    result.bills += 1
                    for quota in bill.quotas:
                        row = _lookup_quota_with_fallback(con, lib, quota.no)
                        if row is None:
                            result.missing.append((bill.code, quota.no))
                            continue
                        qty = _num(quota.qty)
                        A += _num(row[1]) * qty
                        B += _num(row[2]) * qty
                        C += _num(row[3]) * qty
    finally:
        con.close()

    A1, C1 = A, C
    # 取费前先把人材机定到分，再逐项取费并按"分项四舍五入后相加"出总造价，
    # 否则会出现 0.01 的舍入缺口（K 用未舍入基数算、各项却是舍入值）。
    Aq, Bq, Cq = q2(A), q2(B), q2(C)
    E1q = q2(Aq * (rates["安全文明环保费"] + rates["临时设施费"]) / 100)
    E2q = q2(Aq * rates["其他总价措施费"] / 100)
    Eq = E1q + E2q
    Fq = q2(Aq * (rates["企业管理费"] + rates["附加税_市区"]) / 100)
    Gq = q2(Aq * rates["利润"] / 100)
    Hq = q2((Aq + Cq) * (rates["社会保险费"] + rates["住房公积金"] + rates["工程排污费"]) / 100)
    Jq = q2((Aq + Bq + Cq + Eq + Fq + Gq + Hq) * rates["税金"] / 100)
    Kq = Aq + Bq + Cq + Eq + Fq + Gq + Hq + Jq

    result.fee = {
        "A": Aq, "B": Bq, "C": Cq,
        "E1": E1q, "E2": E2q, "E": Eq,
        "F": Fq, "G": Gq, "H": Hq, "J": Jq, "K": Kq,
    }
    return result
