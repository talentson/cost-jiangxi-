# -*- coding: utf-8 -*-
"""按计价体系组价：一套清单 + 一套定额 + 一套费用程序，三者必须同源。

三套体系分开走，禁止互相顶替：
  - `jx-2008-2004`：GB50500-2008 清单 + 江西 2004/2006 神机妙算序列定额（`out/sjms_quota.sqlite`
    的 `quota`）+ 江西 2004 费用文件（`out/取费程序_江西2004.csv`）。基价法。
  - `jx-2013-2017`：GB50500-2013 清单 + 江西 2017 序列定额 + 2017 费用定额（`out/rates_2017.json`）。
    **2017 序列在 `gld.sqlite` 里只有编号与名称，没有单位/基价/消耗量**（见
    `docs/superpowers/plans/2017-quota-schema.md`），所以取不到价时记 `missing` 并非 0 退出，
    不得改从 2004 库里借价填空，也不得借 2017 费率去算 2004 基价。
  - `jx-2024-pending`：GBT50500-2024 清单 + 尚无定额序列 + 2024 增值税口径。一律 `status="待核实"`。

金额：全 `Decimal`，逐项两位四舍五入后再相加；查不到就记 `missing`，不当 0 静默通过。
"""
from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

from tools.engine import fee_program
from tools.engine.fee_program import FeeOutcome, FeeProgramError, q2
from tools.engine.system_registry import (
    MixedSystemError,
    UnknownSystemError,
    get_system,
)
from tools.model.project import Project

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
GLD = os.path.join(WS, "out", "gld.sqlite")
RATES = fee_program.RATES_2017
ZERO = Decimal("0")

PROFESSION_LIB = {
    "建筑工程": "tj2005",
    "装饰工程": "zs2005",
    "安装工程": "az2005",
    "市政建筑工程": "sz2006",
    "市政安装工程": "sz2006",
    "园林绿化工程": "yl2006",
}

# 各体系的总造价键：2008 取江西2004费用文件的「总造价」（程序里是 M 行，
# 该文件的 K 是增值税进项税额、L 是销项税额，M 才是总造价）；后两套都叫「总造价」。
TOTAL_KEY_2008 = "M"


def _num(x) -> Decimal:
    try:
        return Decimal(str(x).replace(",", "").strip())
    except Exception:
        return ZERO


@dataclass(frozen=True)
class QtyConversion:
    """进基价的工程量（定额单位）与它用的单位系数。"""
    qty: Decimal
    factor: Decimal
    factor_missing: bool


def convert_qty(quota_qty, unit_factor) -> QtyConversion:
    """清单单位工程量 → 定额单位工程量：`÷ 单位系数`，**只除一次**。

    `quota_qty` 是 `QuotaItem.qty`，口径为「清单量 × 含量」（清单单位，见 attach_quotas）。
    基价是**每定额单位**的价，定额单位 = 清单单位 × 单位系数（A1-1：m2 × 100 → 每 100 m² 238.53）。

    系数 0/空是库里的补零占位（`gen_sjms_quota_report` 已写明「不是价格、也不是单位系数」）：
    不按 0 除、也不静默按 1 了事——置 `factor_missing=True` 交上层披露。
    """
    qty = _num(quota_qty)
    raw = unit_factor
    if raw in (None, ""):
        return QtyConversion(qty=q2(qty), factor=Decimal("1"), factor_missing=True)
    factor = _num(raw)
    if factor == ZERO:
        return QtyConversion(qty=q2(qty), factor=Decimal("1"), factor_missing=True)
    return QtyConversion(qty=q2(qty / factor), factor=factor, factor_missing=False)


CN_FEE_KEYS = ("分部分项", "措施", "其他", "规费", "税金", "增值税", "总造价")


def check_fee_keys(system_id: str, fee: dict[str, Decimal]) -> list[str]:
    """费用键必须留在本体系的键空间里，返回问题列表（空＝合规）。

    为什么不是「必须是 fee_keys 的子集」：2008 的费用程序有 A..M 与 D1/H1 这类派生行，
    比登记表里那 9 个汇总键多；真正要防的是**混用**——2008 里冒出中文键、
    中文体系里冒出字母键、或者 2024 里冒出「规费」。这几种一出现，说明另一套体系被借过来了。
    """
    problems: list[str] = []
    if system_id == "jx-2008-2004":
        bad = sorted(k for k in fee if k in CN_FEE_KEYS)
        if bad:
            problems.append("2008 体系出现中文费用键（混用了中文体系）：%s" % "、".join(bad))
        return problems
    allowed = set(get_system(system_id).fee_keys)
    extra = sorted(k for k in fee if k not in allowed)
    if extra:
        problems.append("%s 出现本体系之外的费用键：%s（合法键：%s）"
                        % (system_id, "、".join(extra), "、".join(sorted(allowed))))
    if system_id == "jx-2024-pending" and "规费" in fee:
        problems.append("2024 口径没有「规费」这一项，出现即使用了旧口径")
    return problems


@dataclass
class PriceResult:
    profession: str
    system_id: str = ""
    status: str = "可用"
    fee: dict[str, Decimal] = field(default_factory=dict)
    missing: list[tuple[str, str, str]] = field(default_factory=list)   # (清单编码, 定额号, 原因)
    unit_factor_missing: list[tuple[str, str, str]] = field(default_factory=list)
    # ↑ 单位系数缺源（库内补零占位）：按 1 换算但必须披露；Task 7
    missing_items: list[str] = field(default_factory=list)              # 未取到的费项
    zero_assumed: list[str] = field(default_factory=list)                # 公式里取 0 的变量
    rate_source: str = ""
    program_id: str = ""
    total_key: str = "总造价"
    labor: Decimal = ZERO          # 定额人工费合计（人材机分列，供跨专业核对用）
    material: Decimal = ZERO       # 定额材料费合计
    machine: Decimal = ZERO        # 定额机械费合计
    bills: int = 0
    note: str = ""

    def total(self) -> Decimal:
        return self.fee.get(self.total_key, ZERO)

    def check(self) -> Decimal:
        """恒等式：总造价 − Σ各组成项，应为 0.00。

        组成项按体系取，不混用：2008 是 A..J 减进项税额 K 加销项税额 L；
        2013 是 分部分项+措施+其他+规费+税金；2024 是 分部分项+措施+其他+增值税。
        """
        if self.system_id == "jx-2008-2004":
            parts = sum((self.fee.get(k, ZERO) for k in "ABCDEFGHIJ"), ZERO)
            implied = parts - self.fee.get("K", ZERO) + self.fee.get("L", ZERO)
        elif self.system_id == "jx-2024-pending":
            implied = sum((self.fee.get(k, ZERO) for k in
                           ("分部分项", "措施", "其他", "增值税")), ZERO)
        else:
            implied = sum((self.fee.get(k, ZERO) for k in
                           ("分部分项", "措施", "其他", "规费", "税金")), ZERO)
        return self.total() - implied


def load_rates(profession: str) -> dict[str, Decimal]:
    """兼容入口：只给 2017 费率，专供 `jx-2013-2017`。其他体系不得调用。"""
    return fee_program.load_rates_2017(profession)


def _backfill_libs(primary: str) -> list[str]:
    libs: list[str] = []
    for lib in (primary, *PROFESSION_LIB.values()):
        if lib and lib not in libs:
            libs.append(lib)
    return libs


def _lookup_quota(con: sqlite3.Connection, lib: str, no: str):
    return con.execute(
        'SELECT "基价","人工费","材料费","机械费","单位系数" FROM quota '
        'WHERE 库=? AND 编号=? LIMIT 1',
        (lib, no),
    ).fetchone()


def _lookup_quota_with_fallback(con: sqlite3.Connection, primary_lib: str, no: str):
    for lib in _backfill_libs(primary_lib):
        row = _lookup_quota(con, lib, no)
        if row is not None:
            return row, lib
    return None, ""


def _bill_loop(project: Project):
    for unit in project.units:
        for section in unit.sections:
            for bill in section.bills:
                yield bill


# ---------------------------------------------------------------- 各体系分支
def _price_2008(project: Project, profession: str, db_path: str | None,
                result: PriceResult) -> None:
    lib = PROFESSION_LIB.get(profession)
    if lib is None:
        raise ValueError("专业未映射到定额库：%s" % profession)
    program = fee_program.load_program_2004(profession)
    labor = material = machine = ZERO
    con = sqlite3.connect("file:%s?mode=ro" % (db_path or DB).replace("\\", "/"), uri=True)
    try:
        for bill in _bill_loop(project):
            result.bills += 1
            for quota in bill.quotas:
                row, _lib = _lookup_quota_with_fallback(con, lib, quota.no)
                if row is None:
                    result.missing.append((bill.code, quota.no, "定额库无此编号"))
                    continue
                qty_cv = convert_qty(quota.qty, row[4])
                if qty_cv.factor_missing:
                    # 系数缺源：不按 0 除、也不静默按 1。记账并在 status 里披露。
                    result.unit_factor_missing.append(
                        (bill.code, quota.no, "定额单位系数缺源（补零占位），已按 1 换算，须核实"))
                qty = qty_cv.qty
                labor += _num(row[1]) * qty
                material += _num(row[2]) * qty
                machine += _num(row[3]) * qty
    finally:
        con.close()

    # 直接工程费 A = 人工+材料+机械（2004 工料法口径）；单价措施费 B 与未计价材料 C 无源即 0，
    # 由程序里的 B1/C 行显性记 0，不在这里偷偷补数。
    result.labor, result.material, result.machine = q2(labor), q2(material), q2(machine)
    inputs = {"A": q2(labor + material + machine), "A1": q2(labor),
              "B": ZERO, "B1": ZERO, "C": ZERO}
    outcome = fee_program.evaluate(program, inputs)
    _absorb(result, outcome)
    result.status = "可用" if not result.missing_items else "费率部分缺源"


def _price_2013(project: Project, profession: str, db_path: str | None,
                result: PriceResult) -> None:
    """2017 序列在库里只有编号与名称，无基价/消耗量 → 取不到价，全记 missing。"""
    gld = db_path or GLD
    con = sqlite3.connect("file:%s?mode=ro" % gld.replace("\\", "/"), uri=True)
    try:
        for bill in _bill_loop(project):
            result.bills += 1
            for quota in bill.quotas:
                hit = con.execute(
                    "SELECT 1 FROM norm_item WHERE code=? AND series LIKE '%2017%' LIMIT 1",
                    (quota.no,)).fetchone()
                result.missing.append((
                    bill.code, quota.no,
                    "2017 序列有编号但库内无单位/基价/消耗量" if hit
                    else "不在江西2017序列"))
    finally:
        con.close()
    rates = fee_program.load_rates_2017(profession)
    outcome = fee_program.program_2017(rates, ZERO, ZERO)
    _absorb(result, outcome)
    result.status = "缺定额价"


def _price_2024(project: Project, profession: str, db_path: str | None,
                result: PriceResult) -> None:
    for bill in _bill_loop(project):
        result.bills += 1
        for quota in bill.quotas:
            result.missing.append((bill.code, quota.no, "2024 口径无定额序列（待核实）"))
    outcome = fee_program.program_2024(ZERO, ZERO, ZERO)
    _absorb(result, outcome)
    result.status = "待核实"


def _absorb(result: PriceResult, outcome: FeeOutcome) -> None:
    result.fee = dict(outcome.fee)
    result.total_key = outcome.total_key
    result.missing_items = list(outcome.missing_items)
    result.zero_assumed = list(outcome.zero_assumed)
    result.rate_source = outcome.source
    result.program_id = outcome.program_id
    result.note = outcome.note


# ---------------------------------------------------------------- 对外入口
def price_std17_project(
    project: Project,
    profession: str = "建筑工程",
    db_path: str | None = None,
) -> PriceResult:
    """2017 定额基价法试算（数据源：std17_item_v2 的 A 级 OCR 条目）。

    这是试算路径，不是官方统一基价，也不得作为审定结果。
    2017 无消耗量，但 OCR 条目可能带基价与人材机费用：
      分部分项 = Σ(基价 × 数量)；措施/规费/税金按 2017 费用定额（基数=定额人工费/人工+机械）。
    缺项一律记 missing，不补数。status 一律「待核实」，成功时也不得标成「可用」。
    """
    rates = fee_program.load_rates_2017(profession)
    labor = machine = fenbu = ZERO
    result = PriceResult(profession=profession, system_id="jx-2013-2017",
                         status="待核实", total_key="总造价")
    con = sqlite3.connect("file:%s?mode=ro" % (db_path or DB).replace("\\", "/"), uri=True)
    try:
        for bill in _bill_loop(project):
            result.bills += 1
            for quota in bill.quotas:
                row = con.execute(
                    'SELECT "基价","人工费","材料费","机械费","单位" FROM std17_item_v2 WHERE "定额编号"=? LIMIT 1',
                    (quota.no,),
                ).fetchone()
                if row is None:
                    result.missing.append((bill.code, quota.no, "std17_item_v2 无此编号"))
                    continue
                # 定额单位是 100m² / 10m³ 这类量表单位，必须按系数归一，否则金额放大 10–1000 倍
                from tools.engine.quota_lib import _unit_factor
                factor = _num(_unit_factor(row[4])) or Decimal("1")
                qty = _num(quota.qty) / factor
                fenbu += _num(row[0]) * qty
                labor += _num(row[1]) * qty
                machine += _num(row[3]) * qty
    finally:
        con.close()

    outcome = fee_program.program_2017(rates, q2(labor), q2(machine))
    cuoshi = outcome.fee.get("措施", ZERO)
    guifei = outcome.fee.get("规费", ZERO)
    fenbu = q2(fenbu)
    tax_rate = rates.get("_税金_一般计税", Decimal("9"))
    shui = q2((fenbu + cuoshi + guifei) * tax_rate / 100)
    fee = {"分部分项": fenbu, "措施": cuoshi, "其他": ZERO,
           "规费": guifei, "税金": shui, "总造价": fenbu + cuoshi + guifei + shui}
    _absorb(result, outcome)
    result.fee = fee
    result.labor, result.material, result.machine = q2(labor), ZERO, q2(machine)
    # OCR 试算不得晋级为「可用」，缺项时仍保持待核实并保留 missing。
    result.status = "待核实"
    return result


def price_project(
    project: Project,
    *,
    system_id: str,
    profession: str,
    db_path: str | None = None,
) -> PriceResult:
    """按体系组价。清单、定额、费用程序必须同属一套，否则 raise。"""
    system = get_system(system_id)          # 未知体系 → UnknownSystemError
    bound = getattr(project, "system_id", None)
    if bound and bound != system_id:
        raise MixedSystemError(
            "工程已绑定体系 %s，不能按 %s 组价（不覆盖、不混算）。" % (bound, system_id))
    if system_id == "jx-2024-pending":
        project.status = "待核实"

    result = PriceResult(profession=profession, system_id=system_id,
                         status=system.status, total_key=TOTAL_KEY_2008
                         if system_id == "jx-2008-2004" else "总造价")
    try:
        if system_id == "jx-2008-2004":
            _price_2008(project, profession, db_path, result)
        elif system_id == "jx-2013-2017":
            _price_2013(project, profession, db_path, result)
        else:
            _price_2024(project, profession, db_path, result)
    except FeeProgramError as exc:
        result.status = "费率缺源"
        result.note = str(exc)
        raise
    problems = check_fee_keys(system_id, result.fee)
    if problems:
        # 键空间混用是体系级错误：直接失败，不返回一个「看起来能对账」的结果
        result.status = "体系混用"
        raise FeeProgramError("；".join(problems))
    return result
