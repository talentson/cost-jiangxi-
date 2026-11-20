# -*- coding: utf-8 -*-
"""取费程序：按计价体系分别取费率、分别套公式，禁止跨体系借费率。

三套体系三份程序，谁也不能顶替谁：
  - jx-2008-2004：`out/取费程序_江西2004.csv` 里「定额计价工料法 / 费用文件 / 一般计税 /
    13清单04定额」那一族的 Summary 行（江西省 2004 费用定额）。费率与基数公式都是原文，
    代码里不写死任何百分数。
  - jx-2013-2017：`out/rates_2017.json`（官方 2017 费用定额 T01–T04）+ 本文
    `program_2017()` 的项次结构。基数按该文件的 `_基数_措施`／`_基数_规费` 取。
  - jx-2024-pending：只出 `分部分项／措施／其他／增值税／总造价` 五项，**无规费**，
    `status` 一律「待核实」；费率以 2024 附件1 为准，未取到的项记 missing，不借用 2017。

为什么要做成「程序 + 表达式求值」而不是一串 if：
 2004 的取费程序里有 42 行、13 个非零费率、基数公式互相嵌套（G 的基数含 F，H 的基数含 G，
 I 的基数含 H），写成 if 必然把顺序和基数写错；原文 CSV 已经给了序号与公式，照着算即可。

纪律：
  - 全部 Decimal，逐项两位四舍五入后再相加（与老引擎同一舍入口径，避免 0.01 缺口）；
  - 公式里出现但不认识的变量（甲供材料费、分包方直接费等）取 0，但必须记进 `zero_assumed`，
    不允许默默吃掉；
  - 取不到费率的项记进 `missing_items`，金额记 0 并在结果里显性列出，不拿别的体系补齐。
"""
from __future__ import annotations

import csv
import io
import json
import os
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(WS, "out")
FEE_CSV_2004 = os.path.join(OUT, "取费程序_江西2004.csv")
RATES_2017 = os.path.join(OUT, "rates_2017.json")
D0 = Decimal("0.01")
D6 = Decimal("0.000001")
ZERO = Decimal("0")


class FeeProgramError(ValueError):
    """取费程序不可用（文件缺失、专业无程序、公式无法解析）。"""


def q2(x: Decimal) -> Decimal:
    return Decimal(x).quantize(D0, rounding=ROUND_HALF_UP)


def q6(x: Decimal) -> Decimal:
    """量（不是钱）用 6 位收口：2 位会把 0.001 定额单位抹成 0（2026-11-19 实测的静默归零）。"""
    return Decimal(x).quantize(D6, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------- 表达式求值
class _Expr:
    """只支持 + - * / 括号、数字、百分号、变量名的最小求值器（Decimal）。

    `lookup(name)` 负责取变量值：程序里的名字既可能是引擎给的输入（A/B/C），
    也可能是同一程序里的另一行（D 的基数引用 D2），由调用方按依赖递归解析。
    """

    def __init__(self, text: str, lookup, zero_assumed: set[str]):
        self.t = text or ""
        self.i = 0
        self.lookup = lookup
        self.zero_assumed = zero_assumed

    def run(self) -> Decimal:
        if not self.t.strip():
            return ZERO
        value = self._expr()
        self._skip()
        if self.i < len(self.t):
            raise FeeProgramError("公式无法解析：%r（停在 %r）" % (self.t, self.t[self.i:]))
        return value

    def _skip(self):
        while self.i < len(self.t) and self.t[self.i] in " \t":
            self.i += 1

    def _peek(self) -> str:
        self._skip()
        return self.t[self.i] if self.i < len(self.t) else ""

    def _expr(self) -> Decimal:
        value = self._term()
        while True:
            c = self._peek()
            if c == "+":
                self.i += 1
                value = value + self._term()
            elif c == "-":
                self.i += 1
                value = value - self._term()
            else:
                return value

    def _term(self) -> Decimal:
        value = self._factor()
        while True:
            c = self._peek()
            if c == "*":
                self.i += 1
                value = value * self._factor()
            elif c == "/":
                self.i += 1
                divisor = self._factor()
                if divisor == 0:
                    raise FeeProgramError("公式除零：%r" % self.t)
                value = value / divisor
            else:
                return value

    def _factor(self) -> Decimal:
        c = self._peek()
        if c == "-":
            self.i += 1
            return -self._factor()
        if c == "+":
            self.i += 1
            return self._factor()
        if c == "(":
            self.i += 1
            value = self._expr()
            if self._peek() != ")":
                raise FeeProgramError("括号不配对：%r" % self.t)
            self.i += 1
            return value
        if c.isdigit() or c == ".":
            return self._number()
        if c.isalpha() or c == "_":
            return self._ident()
        raise FeeProgramError("公式里出现非法字符 %r：%r" % (c, self.t))

    def _number(self) -> Decimal:
        start = self.i
        while self.i < len(self.t) and (self.t[self.i].isdigit() or self.t[self.i] == "."):
            self.i += 1
        text = self.t[start:self.i]
        value = Decimal(text)
        if self.i < len(self.t) and self.t[self.i] == "%":
            self.i += 1
            value = value / Decimal(100)
        return value

    def _ident(self) -> Decimal:
        start = self.i
        while self.i < len(self.t) and (self.t[self.i].isalnum() or self.t[self.i] == "_"):
            self.i += 1
        name = self.t[start:self.i]
        value = self.lookup(name)
        if value is None:
            self.zero_assumed.add(name)
            return ZERO
        return value


# ---------------------------------------------------------------- 程序模型
@dataclass(frozen=True)
class FeeStep:
    code: str
    seq: str
    name: str
    base: str
    ratio: Decimal | None
    output: bool


@dataclass(frozen=True)
class FeeProgram:
    program_id: str
    series: str
    source: str
    file_key: str
    steps: tuple[FeeStep, ...]
    total_key: str
    inputs: tuple[str, ...]
    note: str = ""

    def codes(self) -> tuple[str, ...]:
        return tuple(s.code for s in self.steps)


@dataclass
class FeeOutcome:
    fee: dict[str, Decimal] = field(default_factory=dict)
    total_key: str = ""
    total_expr: str = ""          # 总造价行的 base 原文（恒等式依据，见 pricing.check）
    missing_items: list[str] = field(default_factory=list)
    empty_row_items: list[str] = field(default_factory=list)
    zero_assumed: list[str] = field(default_factory=list)
    program_id: str = ""
    source: str = ""
    note: str = ""

    def total(self) -> Decimal:
        return self.fee.get(self.total_key, ZERO)


def _clean(v: str) -> str:
    return (v or "").strip().strip("'").strip()


def _ratio(v: str) -> Decimal | None:
    text = _clean(v)
    if not text:
        return None
    try:
        return Decimal(text)
    except Exception:
        return None


# ---------------------------------------------------------------- 2004 程序
# 工料法是基价法直接费口径，A/B/C 由引擎按定额基价给出，不在程序里重算。
INPUT_CODES_2004 = ("A", "A1", "B", "B1", "C")


def _rows_2004() -> list[dict]:
    if not os.path.isfile(FEE_CSV_2004):
        raise FeeProgramError("缺少 2004 取费程序：%s（不得改用 2017 费率）" % FEE_CSV_2004)
    with io.open(FEE_CSV_2004, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def pick_2004_file(profession: str, rows: list[dict] | None = None,
                   tax_method: str = "一般计税") -> str:
    """按专业挑 2004 费用文件（工料法 / 费用文件 / 13清单04定额 那一族）。

    专业名与文件名不同（建筑工程挂在「建筑装饰工程」组下），所以先按 basename 精确匹配，
    再不中就用 `fee_registry.BASE_ALIAS` 的别名，最后才退到「多专业汇总」。
    """
    rows = rows if rows is not None else _rows_2004()
    prefix = "定额计价工料法__费用文件__%s__13清单04定额__" % tax_method
    files = sorted({_clean(r["__file"]) for r in rows if _clean(r["__file"]).startswith(prefix)})
    if not files:
        raise FeeProgramError(
            "2004 取费程序里没有「%s」这一族（共 %d 个程序）；不得改用 2017 费率。"
            % (prefix, len({_clean(r["__file"]) for r in rows})))
    exact = [f for f in files if f.rsplit("__", 1)[-1].split(".")[0] == profession]
    if exact:
        return exact[0]
    try:
        from tools.engine.fee_registry import BASE_ALIAS
    except Exception:                                    # pragma: no cover
        BASE_ALIAS = {}
    names = BASE_ALIAS.get(profession, [profession])
    for name in names:
        hit = [f for f in files if f.rsplit("__", 1)[-1].split(".")[0] == name]
        if hit:
            return hit[0]
    multi = [f for f in files if "多专业汇总" in f]
    if multi:
        return multi[0]
    raise FeeProgramError(
        "2004 取费程序里没有专业「%s」的费用文件；候选：%s" % (profession, "；".join(files)))


def load_program_2004(profession: str, tax_method: str = "一般计税") -> FeeProgram:
    rows = _rows_2004()
    file_key = pick_2004_file(profession, rows, tax_method)
    prog = [r for r in rows if _clean(r["__file"]) == file_key and _clean(r["__table"]) == "Summary"]
    steps = []
    for r in prog:
        code = _clean(r["CostCode"])
        if not code:
            continue
        steps.append(FeeStep(
            code=code,
            seq=_clean(r["SequenceNo"]),
            name=_clean(r["Description"]),
            base=_clean(r["BaseAmount"]),
            ratio=_ratio(r["CostRatio"]),
            output=_clean(r["Output"]) in ("1", "True", "true"),
        ))
    if not steps:
        raise FeeProgramError("2004 费用文件 %s 没有 Summary 行" % file_key)
    totals = [s.code for s in steps if s.name.startswith("总造价")]
    if not totals:
        raise FeeProgramError("2004 费用文件 %s 缺「总造价」行，无法闭合" % file_key)
    return FeeProgram(
        program_id="jx-2004-fee",
        series="江西2004序列定额",
        source=FEE_CSV_2004,
        file_key=file_key,
        steps=tuple(steps),
        total_key=totals[-1],
        inputs=INPUT_CODES_2004,
        note="费率与基数公式取自江西2004费用文件原文（工料法·%s）" % tax_method,
    )


# ---------------------------------------------------------------- 2013 程序
# 2017 费用定额：基数见 rates_2017.json 的 _基数_措施 / _基数_规费。
PROGRAM_2017_ID = "jx-2017-fee"
FEE_KEYS_2017 = ("分部分项", "措施", "其他", "规费", "税金", "总造价")


def load_rates_2017(profession: str) -> dict[str, Decimal]:
    if not os.path.isfile(RATES_2017):
        raise FeeProgramError("缺少 2017 费率表：%s" % RATES_2017)
    data = json.load(io.open(RATES_2017, encoding="utf-8"))
    raw = data.get("professions", {}).get(profession)
    if raw is None:
        raise FeeProgramError("2017 费率表里没有专业：%s" % profession)
    rates = {}
    for k, v in raw.items():
        if k.startswith("_"):
            continue
        try:
            rates[k] = Decimal(str(v))
        except Exception:
            continue
    rates["_税金_一般计税"] = Decimal(str(data.get("税金_一般计税", 9)))
    rates["_基数_措施"] = str(raw.get("_基数_措施", "定额人工费"))
    rates["_基数_规费"] = str(raw.get("_基数_规费", "定额人工费+定额机械费"))
    return rates


def program_2017(rates: dict[str, Decimal], labor: Decimal, machine: Decimal,
                 material: Decimal = ZERO) -> FeeOutcome:
    """2017 费用定额：措施按定额人工费，规费按定额人工费+定额机械费，税金 9%（一般计税）。
    分部分项 = 人工+材料+机械+管理费+利润；材料缺省为 0，兼容旧调用。"""
    missing: list[str] = []
    need = ("安全文明环保费", "临时设施费", "其他总价措施费", "企业管理费", "利润",
            "社会保险费", "住房公积金", "工程排污费")
    for k in need:
        if k not in rates:
            missing.append(k)
    base_cs = labor if rates.get("_基数_措施", "").startswith("定额人工费") else labor + machine
    cuoshi = q2(base_cs * sum((rates.get(k, ZERO) for k in
                              ("安全文明环保费", "临时设施费", "其他总价措施费")), ZERO) / 100)
    guanli = q2(base_cs * rates.get("企业管理费", ZERO) / 100)
    lirun = q2(base_cs * rates.get("利润", ZERO) / 100)
    fenbu = q2(labor + material + machine + guanli + lirun)  # 人材机+管理+利润
    guifei = q2((labor + machine) * sum(
        (rates.get(k, ZERO) for k in ("社会保险费", "住房公积金", "工程排污费")), ZERO) / 100)
    qita = ZERO
    tax_rate = rates.get("_税金_一般计税", Decimal(9))
    shui = q2((fenbu + cuoshi + qita + guifei) * tax_rate / 100)
    total = fenbu + cuoshi + qita + guifei + shui
    fee = {"分部分项": fenbu, "措施": q2(cuoshi), "其他": q2(qita),
           "规费": guifei, "税金": shui, "总造价": q2(total)}
    return FeeOutcome(fee=fee, total_key="总造价", missing_items=missing,
                      zero_assumed=[], program_id=PROGRAM_2017_ID,
                      source=RATES_2017, note="2017 费用定额 T01–T04；基数 %s / %s"
                      % (rates.get("_基数_措施"), rates.get("_基数_规费")))


# ---------------------------------------------------------------- 2024 程序
PROGRAM_2024_ID = "gbt50500-2024-vat"
FEE_KEYS_2024 = ("分部分项", "措施", "其他", "增值税", "总造价")


def program_2024(fenbu: Decimal, cuoshi: Decimal, qita: Decimal,
                 vat_rate: Decimal = Decimal("9")) -> FeeOutcome:
    """2024 口径：分部分项／措施／其他／增值税／总造价，**无规费**（社保+公积金并入人工费）。"""
    base = q2(fenbu + cuoshi + qita)
    vat = q2(base * vat_rate / 100)
    fee = {"分部分项": q2(fenbu), "措施": q2(cuoshi), "其他": q2(qita),
           "增值税": vat, "总造价": base + vat}
    return FeeOutcome(fee=fee, total_key="总造价",
                      missing_items=["措施费率（2024 费用文件未送达）",
                                     "其他项目费率（2024 费用文件未送达）"],
                      zero_assumed=[], program_id=PROGRAM_2024_ID,
                      source="江西2024 附件1（分部分项/措施/其他/增值税四块）",
                      note="2024 口径一律待核实，不出审定件；增值税 %s%%" % vat_rate)


# ---------------------------------------------------------------- 求值
def evaluate(program: FeeProgram, inputs: dict[str, Decimal]) -> FeeOutcome:
    """按依赖关系求值（不能按文件顺序：费用文件是「父项在前、明细在后」，D 的基数引用 D2）。

    已给输入项（A/A1/B/B1/C）直接采用，不重算；其余行按 base 公式递归解析，
    引用到同一程序的另一行时先算那一行，引用到不认识的变量（甲供材料费、分包方直接费、
    各类价差、进项税额细项等）取 0 并记进 `zero_assumed`，不许默默吃掉。
    """
    steps = {s.code: s for s in program.steps}
    memo: dict[str, Decimal] = {k: Decimal(v) for k, v in inputs.items()}
    zero_assumed: set[str] = set()
    visiting: set[str] = set()
    missing: list[str] = []

    def resolve(code: str) -> Decimal:
        if code in memo:
            return memo[code]
        step = steps.get(code)
        if step is None:
            return ZERO
        if code in visiting:
            raise FeeProgramError("取费程序出现循环引用：%s（%s）" % (code, step.base))
        visiting.add(code)
        try:
            if not step.base:
                memo[code] = ZERO
                if step.output and step.ratio is None and step.name:
                    missing.append(step.name)
                return memo[code]
            base = _Expr(step.base, lookup, zero_assumed).run()
            value = base if step.ratio is None else base * step.ratio / 100
            memo[code] = q2(value)
            return memo[code]
        finally:
            visiting.discard(code)

    def lookup(name: str):
        if name in memo:
            return memo[name]
        if name in steps:
            return resolve(name)
        return None

    for step in program.steps:
        resolve(step.code)
    fee = {s.code: q2(memo.get(s.code, ZERO)) for s in program.steps if s.output}
    if program.total_key not in fee:
        fee[program.total_key] = q2(memo.get(program.total_key, ZERO))
    return FeeOutcome(
        fee=fee,
        total_key=program.total_key,
        missing_items=sorted(set(missing)),
        zero_assumed=sorted(zero_assumed),
        program_id=program.program_id,
        source=program.source,
        note=program.note,
    )
