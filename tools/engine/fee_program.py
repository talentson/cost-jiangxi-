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
import sqlite3
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

from tools.engine.errors import PricingError

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(WS, "out")
FEE_CSV_2004 = os.path.join(OUT, "取费程序_江西2004.csv")
RATES_2017 = os.path.join(OUT, "rates_2017.json")
D0 = Decimal("0.01")
D6 = Decimal("0.000001")
ZERO = Decimal("0")


class FeeProgramError(PricingError):
    """取费程序不可用（文件缺失、专业无程序、公式无法解析）。"""

    cause = "fee_program"


class RateMissingError(FeeProgramError):
    """费率缺源：费率文件/费率表里没有该专业（不是映射缺失，也不是混体系）。

    单独成类（外援 D3，2026-11-19）：出件层要按病因分文案，
    靠中文串猜会在改文案时静默失效。
    """

    cause = "rate_missing"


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
    total_expr: str = ""          # 总造价行的 base **原文**（恒等式的依据，见 pricing.check）
    missing_items: list[str] = field(default_factory=list)
    empty_row_items: list[str] = field(default_factory=list)
    # ↑ 与 missing_items 同源的那部分**源件空行**（程序里 rate=None 且 base=''）。
    #   Chief 2026-11-19 裁决：这是源件本来就没有的项（市政/园林的「其他组织措施项目费」
    #   「工程排污费、其他规费」），按 0 计、要披露，但**不算缺源**、不据此拒出数。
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

# 造价行的名称在 181 个费用文件里**不统一**（2026-11-18 实测）：
#   工程造价 17 个程序 ｜ 总造价 27 ｜ 工程总造价 25 ｜ 无造价行 112（分包费/估价项目类，本就不完整）
# 旧写法只认 `name.startswith("总造价")`，于是 市政建筑/市政安装/园林绿化/装饰/安装
# 这 5 个专业 × 2 种计税 = 16 个组合**根本组不了价**（报「缺总造价行」）。按含义取，不按字面。
TOTAL_WORDS_2004 = ("总造价", "工程造价")


def _rows_2004() -> list[dict]:
    if not os.path.isfile(FEE_CSV_2004):
        raise RateMissingError("缺少 2004 取费程序：%s（不得改用 2017 费率）" % FEE_CSV_2004)
    with io.open(FEE_CSV_2004, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _summary_steps(rows: list[dict], file_key: str) -> list:
    """该费用文件的 Summary 行里**有 CostCode** 的那些（空串行不是可执行步骤）。"""
    return [r for r in rows
            if _clean(r["__file"]) == file_key and _clean(r["__table"]) == "Summary"
            and _clean(r["CostCode"])]


def pick_2004_file(profession: str, rows: list[dict] | None = None,
                   tax_method: str = "一般计税") -> str:
    """按专业挑 2004 费用文件（工料法 / 费用文件 / 13清单04定额 那一族）。

    专业名与文件名不同（建筑工程挂在「建筑装饰工程」组下），所以先按 basename 精确匹配，
    再不中就用 `fee_registry.BASE_ALIAS` 的别名，最后才退到「多专业汇总」。
    """
    rows = rows if rows is not None else _rows_2004()
    prefix = "定额计价工料法__费用文件__%s__13清单04定额__" % tax_method
    all_files = sorted({_clean(r["__file"]) for r in rows
                        if _clean(r["__file"]).startswith(prefix)})
    if not all_files:
        raise FeeProgramError(
            "2004 取费程序里没有「%s」这一族（共 %d 个程序）；不得改用 2017 费率。"
            % (prefix, len({_clean(r["__file"]) for r in rows})))
    # **可解析的文件**才有资格当候选：`多专业汇总.FY` 的 Summary 行 CostCode/Output 原文都是空串，
    # 选它会报「没有 Summary 行」，把「专业名不认识」伪装成「文件坏」。
    files = [f for f in all_files if _summary_steps(rows, f)]
    if not files:
        raise FeeProgramError(
            "2004 取费程序里 %s 这一族没有任何可解析的 Summary 行；候选：%s"
            % (prefix, "；".join(all_files)))
    stem = lambda f: f.rsplit("__", 1)[-1].split(".")[0]      # noqa: E731
    exact = [f for f in files if stem(f) == profession]
    if exact:
        return exact[0]
    try:
        from tools.engine.fee_registry import BASE_ALIAS
    except Exception:                                    # pragma: no cover
        BASE_ALIAS = {}
    names = BASE_ALIAS.get(profession, [profession])
    for name in names:
        hit = [f for f in files if stem(f) == name]
        if hit:
            return hit[0]
    multi = [f for f in files if "多专业汇总" in f]
    if multi:
        return multi[0]
    raise FeeProgramError(
        "2004 取费程序里没有专业「%s」的费用文件（不是文件坏，是专业名不在表里）；"
        "本族可用的专业：%s"
        % (profession, "；".join(sorted({stem(f) for f in files}))))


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
    totals = [s.code for s in steps if any(w in s.name for w in TOTAL_WORDS_2004)]
    if not totals:
        raise FeeProgramError(
            "2004 费用文件 %s 没有造价行（该文件可能是分包费/估价项目类，不是完整取费程序；"
            "也可能是新出现的行名——先看文件里带「造价」的行）" % file_key)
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


# ---------------------------------------------------------------- 2004 序列级费率对账
# 序列级费率表落 `out\gld_derived.sqlite`（引擎自有派生库），由
# `tools\engine\load_fee_rate_2004.py` 从数据侧抽取产物装载。
RATE_DB_2004 = os.path.join(OUT, "gld_derived.sqlite")

# 程序行名 → 字典费率名。**带依据**：这些别名是实测同值（2026-11-18 建筑工程/一类工程），
# 不是猜的。名字对不上不代表数字不同，但也不许悄悄跳过——没映射上的会进 `unmapped`。
RATE_ALIAS_2004 = {
    "企业管理费(含税)": "管理费",
    "企业管理费（含税）": "管理费",
    "企业管理费": "管理费",                 # 简易计税里 F 行就叫「企业管理费」
    "临时设施费明细": "临时设施费",
    "夜间施工等六项费明细": "夜间施工等六项费",
    "危险作业意外伤害保险": "危险作业意外伤害险",
    "环保、文明、安全施工费明细": "环保文明施工费",
    "环保、文明、安全施工费": "环保文明施工费",     # 简易计税里 I 行没有「明细」后缀
    "增值税（销项税额)": "销项税额",
    "增值税(销项税额)": "销项税额",
    "七项组织措施项目费": "七项组织措施费",
    "其他组织措施项目费": "其他组织措施费",
    # 市政/园林的程序行叫「安全防护、文明施工措施费」，字典叫「安全文明施工费」；
    # 实测同值（市政建筑 3 = 3、园林 12.44 = 12.44、市政安装 12.61 = 12.61）。
    "安全防护、文明施工措施费": "安全文明施工费",
}

SITE_IDS = {"市区": "1", "县、镇": "2", "非市区、县、镇": "3"}
CLASS_IDS = {"一类工程": "1", "二类工程": "2", "三类工程": "3", "四类工程": "4"}


def _norm_rate_name(name: str) -> str:
    s = (name or "").strip()
    if s.endswith("明细"):
        s = s[: -len("明细")]
    return s.replace("（", "(").replace("）", ")").strip()


def _dict_rates(profession: str, tax_method: str, site: str, project_class: str,
                db_path: str | None = None) -> dict[str, list[dict]]:
    """该专业/计税/所在地/工程类别下的字典费率：费率名 → [{rate,key,cond}]。

    所在地与工程类别用**名称**传参，ID 从静态表读（不硬编码）。

    两条实测口径（2026-11-18）：
      ① 条件串有两种形态：`ProjectSiteDictID=1,ProjectTypeID=1`（所在地区+类别）与
         **只有** `ProjectSiteDictID=1`（761 行，费率不按类别分档）；带 `#` 前缀也已见到。
         所以查询按「所在地」取，再在 Python 侧优先类别精确匹配、类别为空的行兜底。
      ② 更具体的维度优先：同一费率名既有类别精确值又有不分档值时，用精确值。
    """
    path = db_path or RATE_DB_2004
    if not os.path.isfile(path):
        raise FeeProgramError(
            "缺序列级费率库：%s（先跑 tools\\engine\\load_fee_rate_2004.py）" % path)
    site_id = SITE_IDS.get(site)
    class_id = CLASS_IDS.get(project_class)
    if site_id is None or class_id is None:
        raise FeeProgramError("工程所在地/工程类别无法映射：%s / %s" % (site, project_class))
    con = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            "select ratio_name,ratio_key,cond,rate,site_id,project_class_id "
            "from fee_rate_2004 where specialty=? and tax_method=?",
            (profession, tax_method)).fetchall()
    except sqlite3.Error as exc:
        raise RateMissingError("读序列级费率失败（表缺失？先跑装载脚本）：%s" % exc) from exc
    finally:
        con.close()

    # 三档维度，按具体程度分桶（实测：同一张表里三种条件形态并存）
    #   ① 所在地 + 工程类别    `ProjectSiteDictID=x,ProjectTypeID=y`
    #   ② 只有所在地           `ProjectSiteDictID=x`（761 行，费率不按类别分档）
    #   ③ 政策档（无地无类）     `高值` / `计取扬尘费` / `不计取扬尘费`（扬尘费口径开关）
    buckets = {"class": {}, "site": {}, "policy": {}}
    for r in rows:
        name = (r["ratio_name"] or "").strip()
        rate = (r["rate"] or "").strip()
        if not name or rate == "":
            continue
        rs, rc = r["site_id"], r["project_class_id"]
        if rc == class_id and rs == site_id:
            scope = "class"
        elif rc is None and rs is None:
            scope = "policy"
        elif rc is None and rs == site_id:
            scope = "site"
        else:
            continue
        bucket = buckets[scope].setdefault(name, [])
        if not any(x["rate"] == rate for x in bucket):
            bucket.append({"rate": rate, "key": r["ratio_key"], "cond": r["cond"],
                           "scope": scope})
    out: dict[str, list[dict]] = dict(buckets["policy"])
    for scope in ("site", "class"):                    # 越具体越优先
        for name, items in buckets[scope].items():
            out[name] = items
    return out


def _dict_holds(profession: str, tax_method: str, site: str, project_class: str,
                db_path: str | None = None) -> dict[str, list[dict]]:
    """**已列明的待核实格**（费率留空、带原因与旁证）：费率名 → [记录]。

    与 `_dict_rates` 分开：这是「没定」，不是「没配」。混进未映射就会从此没人再管，
    混进不符又会拿一个空值去比——两种都不对。
    """
    path = db_path or RATE_DB_2004
    if not os.path.isfile(path):
        return {}
    site_id = SITE_IDS.get(site)
    class_id = CLASS_IDS.get(project_class)
    con = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            "select ratio_name,ratio_key,cond,site_id,project_class_id,status,reason,evidence "
            "from fee_rate_2004 where specialty=? and tax_method=? "
            "and status is not null and status <> ''",
            (profession, tax_method)).fetchall()
    except sqlite3.Error:
        return {}
    finally:
        con.close()
    out: dict[str, list[dict]] = {}
    for r in rows:
        # 待核实格是三维键：所在地/类别匹配的才算这一档（数据侧故意列了三档）
        if r["site_id"] is not None and r["site_id"] != site_id:
            continue
        if r["project_class_id"] is not None and r["project_class_id"] != class_id:
            continue
        name = (r["ratio_name"] or "").strip()
        if not name:
            continue
        out.setdefault(name, []).append({
            "key": r["ratio_key"], "cond": r["cond"], "status": r["status"],
            "reason": r["reason"], "evidence": r["evidence"]})
    return out


def crosscheck_2004_rates(profession: str, tax_method: str = "一般计税",
                          site: str = "市区", project_class: str = "一类工程",
                          db_path: str | None = None) -> dict:
    """对账：程序里**带费率**的行 vs 序列级字典同维度费率。

    返回 {compared, mismatches, unmapped, rate_rows, dict_names}。
    三条纪律：
      ① 同名多值不挑一个：字典同维度同费率名出现多个不同值 → 记 mismatch（不是任选其一）
      ② 没映射上的行进 `unmapped`，绝不静默跳过（compared + unmapped == rate_rows）
      ③ 只比带费率的行；汇总/穿透行本就无费率，不在比的范围
    """
    program = load_program_2004(profession, tax_method)
    rate_steps = [s for s in program.steps if s.ratio is not None]
    # 字典按**取费专业名**建键，而它常与调用方的专业名不同：
    # 程序文件 `…__园林工程.ZYFY` 的专业名是「园林工程」，调用方传的是「园林绿化工程」
    # （靠 fee_registry.BASE_ALIAS 才选到该文件）。用调用方名字查字典 → 整专业 0 命中。
    dict_specialty = program.file_key.rsplit("__", 1)[-1].rsplit(".", 1)[0] or profession
    dict_map = _dict_rates(dict_specialty, tax_method, site, project_class, db_path)
    if not dict_map:
        dict_map = _dict_rates(profession, tax_method, site, project_class, db_path)
    flat: dict[str, list[dict]] = {}
    for name, items in dict_map.items():
        flat[name] = items
        flat.setdefault(_norm_rate_name(name), items)

    holds_map = _dict_holds(dict_specialty, tax_method, site, project_class, db_path)
    if not holds_map:
        holds_map = _dict_holds(profession, tax_method, site, project_class, db_path)
    flat_holds: dict[str, list[dict]] = {}
    for name, items in holds_map.items():
        flat_holds[name] = items
        flat_holds.setdefault(_norm_rate_name(name), items)

    compared, mismatches, unmapped, ambiguous, holds = 0, [], [], [], []
    for s in rate_steps:
        key = RATE_ALIAS_2004.get(s.name)
        cand = flat.get(key) if key else None
        if cand is None:
            cand = flat.get(s.name) or flat.get(_norm_rate_name(s.name))
        if cand is None:
            hkey = RATE_ALIAS_2004.get(s.name)
            hcand = (flat_holds.get(hkey) if hkey else None) \
                or flat_holds.get(s.name) or flat_holds.get(_norm_rate_name(s.name))
            if hcand:
                # 已列明的待核实：既不是「没配」也不是「值不符」
                holds.append({"code": s.code, "name": s.name,
                              "program_rate": str(s.ratio),
                              "status": hcand[0].get("status") or "待核实",
                              "reason": hcand[0].get("reason"),
                              "evidence": hcand[0].get("evidence"),
                              "key": hcand[0].get("key"),
                              "why": "该档已列明但解析不通（费率留空）；不拿空值去比、也不当缺配"})
                continue
            unmapped.append({"code": s.code, "name": s.name,
                             "program_rate": str(s.ratio),
                             "why": "字典无同维度同名费率（可能换了费率名或该专业无此项）"})
            continue
        if len(cand) > 1:
            # 政策档（如扬尘费「计取/不计取/高值」）本身多值：不挑一个，交人按实际口径选
            hit = [c["rate"] for c in cand if c["rate"] == str(s.ratio)]
            ambiguous.append({"code": s.code, "name": s.name,
                              "program_rate": str(s.ratio),
                              "dict_rate": [c["rate"] for c in cand],
                              "dict_name": _norm_rate_name(s.name),
                              "scope": cand[0]["scope"],
                              "conds": [c["cond"] for c in cand],
                              "program_matches": hit,
                              "reason": "字典同费率名多档（政策档），不挑一个；程序值与其中 %d 档相同"
                                        % len(hit)})
            continue
        dv = cand[0]
        compared += 1
        if Decimal(str(s.ratio)) != Decimal(dv["rate"]):
            mismatches.append({"code": s.code, "name": s.name,
                               "program_rate": str(s.ratio), "dict_rate": dv["rate"],
                               "dict_name": _norm_rate_name(s.name),
                               "ratio_key": dv["key"], "cond": dv["cond"],
                               "scope": dv["scope"],
                               "reason": "程序烘死值与字典同维度值不同"})
    return {"profession": profession, "tax_method": tax_method,
            "site": site, "project_class": project_class,
            "program_id": program.program_id, "file_key": program.file_key,
            "dict_specialty": dict_specialty,
            "rate_rows": len(rate_steps), "compared": compared,
            "mismatches": mismatches, "unmapped": unmapped, "ambiguous": ambiguous,
            "holds": holds,
            "dict_names": sorted(dict_map)}


# ---------------------------------------------------------------- 2013 程序
# 2017 费用定额：基数见 rates_2017.json 的 _基数_措施 / _基数_规费。
PROGRAM_2017_ID = "jx-2017-fee"
FEE_KEYS_2017 = ("分部分项", "措施", "其他", "规费", "税金", "总造价")


def load_rates_2017(profession: str) -> dict[str, Decimal]:
    """2017 费用定额费率表（rates_2017.json）。"""
    if not os.path.isfile(RATES_2017):
        raise RateMissingError("缺少 2017 费率表：%s" % RATES_2017)
    data = json.load(io.open(RATES_2017, encoding="utf-8"))
    raw = data.get("professions", {}).get(profession)
    if raw is None:
        raise RateMissingError("2017 费率表里没有专业：%s" % profession)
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
    empty_rows: list[str] = []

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
                    # 同一件事两个性质：对读者是「这项没参与计算」（披露），
                    # 对判定是「源件本来就没有这行」（按 0，不算缺源）。见 empty_row_items 注释。
                    empty_rows.append(step.name)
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
        total_expr=(steps[program.total_key].base if program.total_key in steps else ""),
        missing_items=sorted(set(missing)),
        empty_row_items=sorted(set(empty_rows)),
        zero_assumed=sorted(zero_assumed),
        program_id=program.program_id,
        source=program.source,
        note=program.note,
    )
