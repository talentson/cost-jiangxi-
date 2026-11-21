# -*- coding: utf-8 -*-
"""按计价体系组价：一套清单 + 一套定额 + 一套费用程序，三者必须同源。

三套体系分开走，禁止互相顶替：
  - `jx-2008-2004`：GB50500-2008 清单 + 江西 2004/2006 神机妙算序列定额（`out/sjms_quota.sqlite`
    的 `quota`）+ 江西 2004 费用文件（`out/取费程序_江西2004.csv`）。基价法。
  - `jx-2013-2017`：GB50500-2013 清单 + 江西 2017 序列定额 + 2017 费用定额（`out/rates_2017.json`）。
    官方统一基价只从派生库 `out/gld_derived.sqlite` 的 `official_quota_2017` 读取，
    且仅采用 `parse_ok=1` 的行；状态一律「待核实」，不得标「可用」或「审定」，
    也不得写入 `gld.sqlite`。取不到价或身份校验未通过时记 `missing`，不得从 2004 库借价。
  - `jx-2024-pending`：GBT50500-2024 清单 + 尚无定额序列 + 2024 增值税口径。一律 `status="待核实"`。

金额：全 `Decimal`，逐项两位四舍五入后再相加；查不到就记 `missing`，不当 0 静默通过。
"""
from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

from tools.engine import fee_program
from tools.engine.fee_program import FeeOutcome, FeeProgramError, q2, q6
from tools.engine.system_registry import (
    MixedSystemError,
    UnknownSystemError,
    get_system,
)
from tools.model.project import Project

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
GLD = os.path.join(WS, "out", "gld.sqlite")
GLD_DERIVED = os.path.join(WS, "out", "gld_derived.sqlite")
RATES = fee_program.RATES_2017
ZERO = Decimal("0")

PROFESSION_LIB = {
    "建筑工程": "tj2005",
    "装饰工程": "zs2005",
    "安装工程": "az2005",
    "市政建筑工程": "sz2006",
    "市政安装工程": "sz2006",
    "园林绿化工程": "yl2006",
    # 以下 5 个按数据侧映射建议表落（2026-11-19，Chief 独立复核 6/6 通过）：
    # 全部落在 tj2005 的章节里，章内可用率 100%（A2 121/121、A6 157/157、A4 502/502、A5 79/79、A1 287/287）。
    # 注意：人工/机械大型土石方**同库不同费率**（工程排污费 0.33 / 0.05），区别在取费不在库；
    #       A1 章人工与机械子目交错，不能按编号区间分配。
    "桩基工程": "tj2005",
    "金属结构制作安装工程": "tj2005",
    "混凝土木构件制作安装工程": "tj2005",
    "人工大型土石方工程": "tj2005",
    "机械大型土石方工程": "tj2005",
}


def dimension_check(project: Project, db_path: str | None = None) -> dict:
    """量纲自检：`Σ(费×qty)` 与 `Σ(费×qty÷单位系数)` **并列输出**（Chief 2026-11-19 定）。

    为什么：2026-11-19 那条「多除一次系数」的 bug 不出 0、不报错、只系统性偏小
    （56/56 条倍数恒等于系数），靠断言抓不到，只有把两个口径并排才当场看得见。

    返回 {"by_qty": {...}, "by_qty_over_factor": {...}, "differs": bool}；
    `by_qty` 是**正确口径**（qty 已是定额单位量）。
    """
    con = sqlite3.connect("file:%s?mode=ro" % (db_path or DB).replace("\\", "/"), uri=True)
    a = b = m1 = m2 = r1 = r2 = ZERO
    try:
        for bill in _bill_loop(project):
            for quota in bill.quotas:
                lib = lib_for_profession("") or ""
                row = None
                for cand in _backfill_libs("tj2005"):
                    row, _prices = _lookup_quota(con, cand, quota.no)
                    if row is not None:
                        lib = cand
                        break
                if row is None:
                    continue
                q = _num(quota.qty)
                f = _num(row[4]) if row[4] not in (None, "") else ZERO
                qf = q / f if f else q
                a += _num(row[1]) * q
                b += _num(row[1]) * qf
                m1 += _num(row[2]) * q
                m2 += _num(row[2]) * qf
                r1 += _num(row[3]) * q
                r2 += _num(row[3]) * qf
    finally:
        con.close()
    by_qty = {"labor": q2(a), "material": q2(m1), "machine": q2(r1)}
    by_div = {"labor": q2(b), "material": q2(m2), "machine": q2(r2)}
    return {"by_qty": by_qty, "by_qty_over_factor": by_div,
            "differs": by_qty != by_div,
            "note": "by_qty 为正确口径（qty 已是定额单位量）；by_qty_over_factor 是 2026-11-19 修掉的错法"}


def tax_input_magnitude_violations(result: "PriceResult") -> list[tuple[str, str]]:
    """进项税额的量级守卫（Chief 2026-11-19 定：等于材料费本身即判红）。

    为什么必须独立于恒等式：`K1` 自己参与 `total_expr`，填什么都能 `check = 0.00`。
    量纲判据：进项税额 ≈ 含税额 × r/(1+r)（0<r<1）⇒ **任何一项进项税额 ≥ 对应金额的 50%
    都是量级错**（把含税额当税额了）。

    返回 [(键, 说明)]；空表示没有量纲错误（「没填」不算错，那是缺源）。
    """
    pairs = (
        ("K1", result.material, "材料费"),
        ("K2", result.machine, "机械费"),
    )
    bad: list[tuple[str, str]] = []
    for key, amount, label in pairs:
        tax = result.fee.get(key, ZERO)
        if amount <= ZERO or tax <= ZERO:
            continue
        if tax >= amount * Decimal("0.5"):
            bad.append((key, "进项税额 %s ≥ %s 的 50%%（%s=%s）：量纲错，疑似把含税额当税额"
                        % (tax, label, label, amount)))
    return bad


def cause_of(exc: BaseException) -> str:
    """体系级异常的**机器可读病因**，供出件层分类出文案（外援 D3）。

    为什么不用中文串匹配：改一句文案就静默失效，而且「少一条映射」曾被归成「费率缺口」
    （界面据此会去补费率数据，而真正缺的是一条映射键）。

    返回值（互不相同，永不为空）：
        unmapped_profession  专业没配定额库映射
        mixed_system         清单/定额/费用不是一套合法组合，或工程已绑定别的体系
        rate_missing         费率文件/费率表缺源
        unknown_system       system_id 不在登记表
        fee_program          其余取费程序类错误（公式/文件结构等）
        其它                 按异常类名兜底，绝不给空串（空串会被当成「第四种病」）
    """
    cause = getattr(exc, "cause", "")
    if cause:
        return str(cause)
    if isinstance(exc, FeeProgramError):
        return "fee_program"
    return type(exc).__name__


# 费用程序里「取不到就按 0」的公式变量，两类后果完全不同（2026-11-19 定性）：
#   工程参数 —— 未发生就没有这笔费用，取 0 金额正确（价差、分包、估价项目、砂浆增减）；
#   进项税额 —— 取 0 就是**少扣进项**，销项税额与总造价偏高，必须披露（材料为主的工程尤其明显）。
ZERO_ASSUMED_KIND = {
    "CLJXSJ": "进项税额未取到",     # 材料进项税额（J1 组成）
    "ZCJXSJ": "进项税额未取到",     # 主材进项税额（J1 组成）
    "SBJXSJ": "进项税额未取到",     # 设备进项税额（J1 组成）
    "JXJXSJ": "进项税额未取到",     # 机械进项税额（J2）
    "RCJJC": "工程参数",           # 人材机价差（G）
    "RGJC": "工程参数",            # 人工价差（G1）
    "FBF_ZJF": "工程参数",         # 分包费_直接费（扣减项）
    "GJXM_CLF": "工程参数",        # 估价项目_材料费（扣减项）
    "SJZJ": "工程参数",            # 砂浆增减（扣减项）
}


def classify_zero_assumed(names: list[str]) -> dict[str, str]:
    """把 `zero_assumed` 的变量名分成「工程参数」与「进项税额未取到」。

    未知名字归「工程参数」会让真缺陷藏起来，所以未知一律标「未分类」——显式可见。
    """
    return {n: ZERO_ASSUMED_KIND.get(n, "未分类") for n in names}


class UnmappedProfessionError(FeeProgramError):
    """专业没有配定额库映射（PROFESSION_LIB 缺键）。

    单独成类的原因（外援 D3，2026-11-19）：出件层原先只有一条尾巴
    「混体系或费率缺源」，把三种病（混体系／费率缺源／专业无映射）盖在一句话里，
    于是「少一条映射」会被记成「费率缺口」去补数据。
    这里带 `cause` 与 `profession`，让出件层按病因分类，不去匹配中文串。
    继承 `FeeProgramError`：CLI 现有的 `except FeeProgramError` 仍然接得住。
    """

    cause = "unmapped_profession"

    def __init__(self, profession: str, message: str):
        super().__init__(message)
        self.profession = profession


def lib_for_profession(profession: str) -> str | None:
    """专业名 → 定额库；**与费用程序选文件走同一张别名表**（`fee_registry.BASE_ALIAS`）。

    别名只许有一处真相：`BASE_ALIAS` 里 `园林绿化工程 → 园林工程` 是程序侧早就用了的规则，
    库映射再不认它，同一个名字就会在两处得到不同判定（外援 D3 的根因）。
    """
    if profession in PROFESSION_LIB:
        return PROFESSION_LIB[profession]
    try:
        from tools.engine.fee_registry import BASE_ALIAS
    except Exception:          # 别名表不可用时退化成精确匹配，不new一套规则
        BASE_ALIAS = {}
    for alias in BASE_ALIAS.get(profession, []):
        if alias in PROFESSION_LIB:
            return PROFESSION_LIB[alias]
    for key, lib in PROFESSION_LIB.items():
        if profession in BASE_ALIAS.get(key, []):
            return lib
    return None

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
    """【已废弃·2026-11-19 删除用】**「清单单位 → 定额单位」换算的历史占位。

    `QuotaItem.qty` 本身就是定额单位量（表-09「数量」列 = 每清单单位的定额单位数），
    再除单位系数会 56/56 条按系数偏小且不报错。函数 `convert_qty` 已删除；
    本类只为兼容旧 import 保留，**任何新代码不得使用**，下次清理一并删除。
    """
    qty: Decimal
    factor: Decimal
    factor_missing: bool


CN_FEE_KEYS = ("分部分项", "措施", "其他", "规费", "税金", "增值税", "总造价")


def check_fee_keys(system_id: str, fee: dict[str, Decimal]) -> list[str]:
    """费用键必须留在本体系的键空间里，返回问题列表（空＝合规）。

    为什么不是「必须是 fee_keys 的子集」：2008 的费用程序有 A..M 与 D1/H1 这类派生行，
    比登记表里那 9 个汇总键多；真正要防的是**混用**——2008 里冒出中文键、
    中文体系里冒出字母键、或者 2024 里冒出「规费」。这几种一出现，说明另一套体系被借过来了。
    """
    problems: list[str] = []
    if system_id in ("jx-2008-2004", "jx-2013-2004"):
        # 两套都走 2004 费用文件（字母键 A–M、总键 M），所以键空间同一套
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
    empty_row_items: list[str] = field(default_factory=list)
    # ↑ 其中属于**源件空行**的部分（程序 rate=None 且 base=''）：按 0 计、要披露，不算缺源
    #   （Chief 2026-11-19 裁决；详见 fee_program.FeeOutcome.empty_row_items）
    fee_missing: set[str] = field(default_factory=set)
    # 2017 口径成分（供 fee-trace 追溯）：人工/材料/机械/措施基数
    parts: dict[str, Decimal] = field(default_factory=dict)
    # ↑ 无源的费项键（该格是「没算」，不是「算出来是 0」）。
    #   2026-11-18：2013/2024 取到价 0 条时正文写 0.00，读者会读成「本工程没有这些费用」，
    #   与附页「缺项 64 条」说的不是一件事。表-04 正文据此写「缺源·不出数」。
    zero_assumed: list[str] = field(default_factory=list)                # 公式里取 0 的变量
    zero_assumed_kind: dict[str, str] = field(default_factory=dict)
    # ↑ 变量名 → 「工程参数」/「进项税额未取到」/「未分类」（见 ZERO_ASSUMED_KIND）
    tax_input_missing: list[str] = field(default_factory=list)
    labor_ratio: Decimal = ZERO
    labor_diff: Decimal = ZERO
    labor_note: str = ""
    labor_base: Decimal = ZERO
    # ↑ **层1 定额价口径人工**，不可被替换值覆盖：labor − labor_base = labor_diff。
    #   留它的理由：出件/复核必须能同时看到「定额价人工」和「市场价人工」两个数，
    #   只留一个，下次谁也不知道价差是从哪个基数起算的。
    labor_by_lib: dict[str, Decimal] = field(default_factory=dict)
    # ↑ 分库人工费合计（2026-11-19）。人工单价按**定额库/专业系列**不同：
    #   tj2005 建筑 23.5→60（×2.553191）｜zs2005 装饰 33.5→73（×2.179104）。
    #   用单一 2.5532 会把装饰行每条多算 1.1717 倍；nas 本件多 700.96
    #   （55,871.29 vs 正确 55,170.33）。所以倍数必须按库取，不能全件一个数。
    labor_series_missing: list[str] = field(default_factory=list)
    # ↑ 本次没给人工单价的库：**留定额价、不硬套别系列倍数**，在 labor_note 里点名。
    #   与「禁止跨套借价」同一纪律：没有出处就不套，写待核实，不默认。
    bill_rules_used: bool = False
    # ↑ 清单规则（bill_rules）有没有参与本次取价。**结构性恒为 False**：
    #   取价路径只按体系选定额库与费用文件，本文件全文不 import bill_rules；
    #   编码合规/项目特征/计量单位校验由清单层单独消费。
    #   所以 8,634.87 是「过了定额与取费」的数，**不是**「过了 2013 清单校验」的数。
    #   没有任何代码路径可以把它置 True——置 True 就等于替清单层作证。
    labor_source: str = ""
    # ↑ 人工单价从哪来（按件工程参数 / 预设常量 / 未接）。空串 = 未接，由
    #   labor_source_note() 写成「定额基期价」，不留给读者猜。

    def price_diff_note(self) -> str:
        """价差口径一句话，给出件层照抄——**永不为空**（2026-11-19，计价界面 的出件开关）。

        三条硬规矩：
          ① 永不为空：出件层「引擎有就照抄」，空串会把整行披露吞掉，比没有更糟；
          ② 只写已算出来的事：没接就说没接，接了说清接到哪一步、哪个库没给单价；
          ③ 材料/机械未接就必须写着未接——它们不是「0」，是「还没算」。

        这样出件层一行代码都不用改，价差接一步，这句话自动变成真话。
        """
        if not self.labor_note:
            # 与界面侧 PRICE_DIFF_FALLBACK 逐字相同——两边相等是有意的：
            # 出件层换引擎值时，抬头那一行文字不变，读者不会以为口径动了；
            # 哪天两边被改岔，界面那条用例会直接红（它断言两者相等）。
            return ("未接入价差：本表为定额基价口径，未含材料/机械市场价差；"
                    "与真实报价不可直接比较")
        if "未生效" in self.labor_note:
            return "%s；与真实报价不可直接比较" % self.labor_note
        return "%s。在材料/机械接上之前，本表仍不可与真实报价直接比较" % self.labor_note
    # ↑ 人工价差（2026-11-19 最小实现）：倍数、人工费差额、披露句。
    #   只改人工费，不重算费率基数——价差进不进取费基数是另一个口径问题。

    def bill_rules_note(self) -> str:
        """清单规则有没有参与取价，一句话给出件层照抄——**永不为空**。

        为什么必须写反向披露（Chief 2026-11-20）：
        这本 19#楼出数时 2013 清单规则并没有被消费。出件抬头若只写「已出数」，
        读者会以为 8,634.87 是过了 2013 清单校验（编码合规、项目特征、计量单位）的数。
        那两件事一件都没跑，所以要把「没跑」说出来。
        """
        if self.bill_rules_used:
            return "清单规则已参与本次取价"
        return ("清单规则未参与本次取价：取价只按体系选定额库与费用文件，"
                "编码合规/项目特征/计量单位校验由清单层单独跑")

    def labor_source_note(self) -> str:
        """人工单价从哪来，一句话给出件层照抄——**永不为空**。

        空串会被出件层当成「引擎没这话」，整行吞掉；留定额价也是一种口径，
        必须写出来，不能让读者以为这件没人工费。
        """
        if self.labor_source:
            return self.labor_source
        return "人工费按定额基期价（未接市场人工单价）"
    # ↑ 其中会把总造价算高的那一类（进项税额）。取 0 时 J=0、销项与总造价偏高——
    #   今天反复防的「看起来正常的数」正是这种，故单独列出来给抬头/报告披露。
    cross_lib_hits: list[tuple[str, str, str, str]] = field(default_factory=list)
    series_hits: list[tuple[str, str, str, str]] = field(default_factory=list)
    cross_family: list[tuple[str, str, str, str, str]] = field(default_factory=list)
    # ↑ 跨专业套用（Chief 2026-11-19）：(清单编码, 定额号, 专业, 定额族, 原因)。
    #   白名单内不报；白名单外报「白名单外」；该专业没给白名单报「未给白名单」——不默认允许。
    # ↑ 分册命中：(清单编码, 定额号, 映射库, 命中库)，且**命中库就是该编号前缀的归属库**。
    #   例：建筑清单套 B5-259（红丹防锈漆），B 系定额只在 zs2005——这是分册分工，不是借价。
    #   与 cross_lib_hits 分开：后者是「命中了非归属库」，才进「受限」。
    ambiguous_quota: list[tuple[str, str, str, list[str]]] = field(default_factory=list)
    # ↑ 同库重号歧义：(清单编码, 定额编号, 库, [候选基价…])。这类**不进金额**，
    #   同时记一条 missing（原因写「歧义」）。实测 42 组全在 sz2006（2026-11-19）。    # ↑ 跨库取价：(清单编码, 定额号, 映射库, 实际命中库)。命中库 ≠ 映射库才记。
    #   2026-11-19 Chief 定：披露只加在状态/报告层（表-04 抬头），**不动金额、不进费项行**。
    #   来由：`_lookup_quota_with_fallback` 主库查不到会按序试全部 5 库，
    #   于是「该专业自己的库没有这条定额」会被静默补上——那正是「禁止跨套借价」的形态。
    rate_source: str = ""
    program_id: str = ""
    total_key: str = "总造价"
    total_expr: str = ""           # 总造价行 base 原文（2008 恒等式按它重放，见 check）
    labor: Decimal = ZERO          # 定额人工费合计（人材机分列，供跨专业核对用）
    material: Decimal = ZERO       # 定额材料费合计
    machine: Decimal = ZERO        # 定额机械费合计
    bills: int = 0
    quota_count: int = 0
    # ↑ 挂了几个定额（含取不到价的）
    priced_quotas: int = 0
    missing_unmapped: list[str] = field(default_factory=list)
    # ↑ **未挂套法**的清单编码（清单下一条定额都没有）。与「挂了但取不到价」是两件事：
    #   2026-11-20 门禁 2 发现：原 `missing` 混着两种语义，界面据此把
    #   「已挂、取不到价」的清单显示成「已挂、已计价」。
    unpriced: list[tuple[str, str, str, str]] = field(default_factory=list)
    # ↑ **挂了但没取到价**：(清单编码, 定额编号, 原因码, 原因原文)。
    #   原因码只有这几个：not_found / parse_fail / ambiguous / unit_missing / name_mismatch
    official_rejected: list[tuple[str, str, str, str]] = field(default_factory=list)
    # ↑ 2017 官方库编号命中但名称/单位不符：(定额号, 源名称|单位, 库名称|单位, 原因)。**不进金额**
    official_unverified: list[tuple[str, str]] = field(default_factory=list)
    # ↑ 命中放行但缺名称/单位、无法校验：(定额号, 说明)。放行要留痕，不许悄悄过
    note: str = ""
    fee_labels: dict[str, str] = field(default_factory=dict)
    # ↑ 费项键 → 费用文件里的行名原文（只有 jx-2008-2004 有；别的体系留空，回落到出件层自己的表）
    fee_order: list[str] = field(default_factory=list)
    # ↑ 行序＝费用文件里的行序（SequenceNo 顺序）。出件层不得再按代号自己排序。

    def total(self) -> Decimal:
        return self.fee.get(self.total_key, ZERO)

    def total_usable(self) -> bool:
        """总造价能不能当造价用：**组成项齐 且 至少取到一条定额价**。

        2026-11-20（阶段 4）新增。为什么不能只看 total_complete()：
        一个编号全错的 2008 工程，missing 记了 1 条（「定额库无此编号」），
        而 missing 按既有契约不参与 total_complete（缺定额 ≠ 组成项不齐），
        于是 total=0.00 且 total_complete()=True —— 页面就会写成「可用 · 0.00」。

        所以闸门要两条一起判，两条都是**判事实**：
          total_complete()  组成项有没有没算的
          priced_quotas > 0 到底有没有取到过一条定额价
        页面/出件层只许用 total_usable() 决定「出数还是出『缺源·不出数』」。
        """
        return self.total_complete() and self.priced_quotas > 0

    def total_complete(self) -> bool:
        """总造价是否由**全部组成项**算出（判事实，不判 status 字符串）。

        - `missing_items` 非空：有组成项没取到价 → 总造价不是全部组成项之和
        - `fee_missing`   非空：该费项整格「没算」（不是算出来 0）
        - `missing`（定额号查不到）**不参与**：那是「缺定额」，与「组成项齐不齐」是两件事。

        为什么要有它：出件层原先只把 status 恰好等于某个字符串当成禁出数，
        「费率部分缺源」就漏过去了——园林族用 A1-1 组价时 status=费率部分缺源、rc=0、总造价照出，
        而 3 个费项其实无源（界面 2026-11-19 实测）。

        **源件空行不算缺源**（Chief 2026-11-19 09:58 裁决）：市政/园林的
        「其他组织措施项目费」「工程排污费、其他规费」在费用程序里 rate=None 且 base=''，
        这三族在费率表里根本没有这些键——是源件本来就没有，按 0 计、要披露（`missing_items`），
        但不构成「总造价不完整」。`empty_row_items` 就是这部分的名单。
        """
        unresolved = set(self.missing_items) - set(self.empty_row_items)
        return not unresolved and not self.fee_missing

    def tax_bias(self) -> tuple[Decimal, Decimal] | None:
        """进项未回填造成的偏差**上限**（元，偏高）：(下限, 上限)。

        估算口径（Chief 2026-11-19 定）：材料按 13%、机械按 9% 的**最大**国家标准税率分离，
        `偏差 = 材料费×13/113 + 机械费×9/109`（上限估算，方向是「我们的 M 偏高这么多」）。
        **税率盘上无出处**，所以这只是上限，不是精确值——披露时必须带这句。
        """
        if not self.tax_input_missing:
            return None
        high = q2(self.material * Decimal("13") / Decimal("113")
                  + self.machine * Decimal("9") / Decimal("109"))
        return (self.total() - high, self.total())

    def trust_level(self) -> str:
        """四档状态（Chief 2026-11-19 裁决，不再一律取最低；未知缺口与已知偏差分开）：

        ① 可用                    —— 无缺源费项、取价全命中、进项已回填
        ② 可用·含已知偏差（进项）  —— 只差进项未回填，且偏差方向与**上限**可给出
        ③ 受限                    —— 取价 0 条／同库重号歧义／跨库借价／部分缺源
        ④ 不可用                  —— 库无可用条目／有缺源费项导致总造价出不来
        """
        unresolved = set(self.missing_items) - set(self.empty_row_items)
        if self.status == "待核实" or (self.status or "").startswith("待核实"):
            return "待核实"
        if self.fee_missing or unresolved:
            return "不可用"
        if self.missing or self.ambiguous_quota:
            return "受限"
        if self.tax_input_missing:
            return "可用·含已知偏差（进项）"
        return "可用"

    def tax_note(self) -> str:
        """进项税额披露句（表-04 抬头用）；没缺时返回空串。

        `K1 = CLJXSJ+ZCJXSJ+SBJXSJ`、`K2 = JXJXSJ` 这四项是**进项税额**，
        组价路径从未回填 → 进项只算了措施费与管理费两段 → `M` 结构性偏高。
        进项税率盘上无出处（2026-11-19 查证：费用程序 0 行带率、费率表 0 键），
        所以现状是「披露不填」，不是漏做。
        """
        if not self.tax_input_missing:
            return ""
        bias = self.tax_bias()
        span = ""
        if bias:
            span = ("；偏差上限约 %s 元（偏高），故总造价真实区间约 [%s, %s]"
                    "（材料按 13%%、机械按 9%% 作上限估算，税率待核实）"
                    % (q2(bias[1] - bias[0]), bias[0], bias[1]))
        return ("进项税额未计取：%s 未回填（材料/机械进项两段为 0）⇒ 总造价结构性偏高；"
                "进项税率盘中无出处，故按缺源披露、不填数%s"
                % ("、".join(self.tax_input_missing), span))

    def cross_lib_note(self) -> str:
        """表-04 抬头披露用的一句话；无跨库命中时返回空串。

        只描述事实，不改金额：字面量与 `cross_lib_hits` 同源，界面直接取用，
        不必自己拼措辞（第二套写法就会出现第二个真相）。
        """
        if not self.cross_lib_hits:
            return ""
        pairs: dict[tuple[str, str], int] = {}
        for _bill, _no, mapped, hit in self.cross_lib_hits:
            pairs[(mapped, hit)] = pairs.get((mapped, hit), 0) + 1
        detail = "、".join("%s→%s %d 条" % (m, h, n) for (m, h), n in sorted(pairs.items()))
        nos = "、".join(sorted({no for _b, no, _m, _h in self.cross_lib_hits}))
        return "跨库取价 %d 条（映射库≠命中库：%s）：%s" % (len(self.cross_lib_hits), detail, nos)

    def component_identity(self) -> tuple[Decimal, Decimal, Decimal]:
        """A 与「人工+材料+机械」的三数对照：(A, 三费之和, 差)。应当 0.00。

        为什么单列一条：今天我把统一方案的 A 报成 182,425.00，而
        55,871.29 + 116,312.37 + 11,240.62 = 183,424.28——差 999.28，这条一跑就露。
        只做对照、不改金额：A 由费用程序给，三费由取价循环分头累加，
        于是「A 与自己请的组成项对不上」这种错，能当场抓住而不是等对账。
        """
        a = self.fee.get("A", ZERO)
        three = q2(self.labor + self.material + self.machine)
        return a, three, q2(a - three)

    def check(self) -> Decimal:
        """恒等式：总造价 − 按组成项重算的 implied，应为 0.00。

        组成项按体系取，不混用：
          2008 —— **按费用文件那一行的 base 原文重放**，不写死字母式。
                  实测（2026-11-18）：181 个费用文件里造价行公式不统一，
                  建筑/装饰/安装是 `…+J − K + L`，市政建筑/市政安装/园林绿化是
                  `…+I − J + K`。写死前者会让后三个专业「数算对了却判成不闭合」→ 拒出表 + 假原因。
          2013 —— 分部分项+措施+其他+规费+税金
          2024 —— 分部分项+措施+其他+增值税（无「规费」）
        """
        if self.system_id in ("jx-2008-2004", "jx-2013-2004"):
            # 第四套（2013 清单 + 2004 定额）同样走 _price_2008 取价、同一份 2004 费用文件，
            # 总造价行公式同源。2026-11-20 文书在真件上抓到：原先只在 2008 分支重放
            # total_expr，第四套落进 else 去求中文键 → 得 0 → total−0 ≡ total，
            # 于是「数是对的却判成恒等式不闭合」→ 出件层拒件。
            if not (self.total_expr or "").strip():
                raise fee_program.FeeProgramError(
                    "2008 恒等式没有依据：total_expr 为空（应由费用文件总造价行给出）。"
                    "不得用写死的字母式冒充——那会把「数对但公式不同」的专业判成不闭合。")
            implied = fee_program._Expr(
                self.total_expr, lambda n: self.fee.get(n, ZERO), set()).run()
            return self.total() - implied
        if self.system_id == "jx-2024-pending":
            implied = sum((self.fee.get(k, ZERO) for k in
                           ("分部分项", "措施", "其他", "增值税")), ZERO)
        else:
            implied = sum((self.fee.get(k, ZERO) for k in
                           ("分部分项", "措施", "其他", "规费", "税金")), ZERO)
        if implied == ZERO and self.total() != ZERO:
            # 判据自检（2026-11-20，D6 教训）：字母键体系（2004 费用文件）落进中文键分支，
            # 组成的每一项都不存在 → implied=0 → check 恰等于 total，被静默算成「不闭合」，
            # 而原因串指向一个根本不存在的金额错误。新增体系忘了加分支时，要**报判据缺分支**，
            # 不能报成金额不符。
            raise fee_program.FeeProgramError(
                "恒等式判据缺体系分支：%s 的总造价 %.2f 非 0，但按组成项重算得 0"
                "（费用键：%s）。这是 check() 的体系分支缺失，不是金额错误——"
                "新增体系必须同时补 check() 分支。"
                % (self.system_id, self.total(), "、".join(sorted(self.fee)) or "无"))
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


# 专业 → 允许套用的定额族（首字母）。**只登记已确认的**，没登记的专业一律视为「未给白名单」，
# 跨族时记「跨专业套用·待核实」，不默认允许（Chief 2026-11-19 定）。
PROFESSION_FAMILY_ALLOW: dict[str, set[str]] = {
    "建筑工程": {"A", "B"},      # A 建筑册 + B 装饰册（刷防锈漆 B5-259、找平层 B1-1 只存在于装饰库）
}

LABOR_PRICE_SERIES: dict[str, tuple[Decimal, Decimal]] = {
    "tj2005": (Decimal("23.5"), Decimal("60")),   # 建筑：综合工日 23.5 → 60，×2.553191
    "zs2005": (Decimal("33.5"), Decimal("73")),   # 装饰：装饰人工 33.5 → 73，×2.179104
}
# ↑ **分系列人工单价**（2026-11-19，计价测试独立实测）。判据①「67/67 条恒为 2.5532」不成立：
#   A 建筑 57/59 条 2.553191、B 装饰 8/8 条 2.179104。把 2.5532 套到装饰行 → 每条多算 1.1717 倍，
#   nas 本件人工 55,170.33 会变成 55,871.29（多 700.96）。
#   只登记**已实测**的两个系列；az2005/sz2006/yl2006 未验，不在表内 → 走 labor_series_missing
#   （留定额价、披露、不硬套），这是「没出处不套」的同一条纪律。


def family_of(no: str) -> str:
    """定额族＝编号首字母（A/B/C/D…）；无字母返回空串。"""
    m = re.match(r"^([A-Za-z]+)", (no or "").strip())
    return m.group(1).upper()[:1] if m else ""


def prefix_owner_lib(con: sqlite3.Connection, no: str) -> str:
    """该定额编号**前缀**在库里归属哪个库（数据推导，不写死常量）。

    例：B5-259 → 前缀 B5 → 只在 zs2005 出现 → 归属 zs2005；
        A6-29  → 前缀 A6 → 只在 tj2005 出现 → 归属 tj2005。
    多个库都有该前缀时返回 ""（归属不明，交上层按借价处理，不猜）。
    """
    m = re.match(r"^([A-Za-z]+\d*)-", (no or "").strip())
    if not m:
        return ""
    prefix = m.group(1) + "-%"
    libs = [r[0] for r in con.execute(
        'SELECT DISTINCT 库 FROM quota WHERE 编号 LIKE ?', (prefix,))]
    return libs[0] if len(libs) == 1 else ""


def _lookup_quota(con: sqlite3.Connection, lib: str, no: str):
    """按（库, 编号）取**唯一**一条；同库内多行且价不同 → 判歧义，不取任意一条。

    实测（2026-11-19）：跨库重号 0 个，但**同库重号 42 个，全在 sz2006，且每组基价都不同**
    （如 2-74：887.33 / 1157.75）。原实现 `LIMIT 1` 取到哪条由行序决定——静默的任意值。
    Chief 定：「裸编码取价 → 歧义，不出数」。

    返回 (row, prices)：row 为 None 时 prices 非空表示歧义。
    """
    cols = '"基价","人工费","材料费","机械费","单位系数"'
    rows = con.execute(
        'SELECT %s FROM quota WHERE 库=? AND 编号=?' % cols, (lib, no)).fetchall()
    if not rows:
        return None, []
    prices = sorted({str(r[0]) for r in rows})
    if len(prices) > 1:
        return None, prices
    return rows[0], []


def _lookup_quota_with_fallback(con: sqlite3.Connection, primary_lib: str, no: str):
    """先主库，再依次试其它库；同库重号歧义时**不前进**，直接把它当歧义报出去。"""
    for lib in _backfill_libs(primary_lib):
        row, prices = _lookup_quota(con, lib, no)
        if prices:
            return None, lib, prices
        if row is not None:
            return row, lib, []
    return None, "", []


def _bill_loop(project: Project):
    for unit in project.units:
        for section in unit.sections:
            for bill in section.bills:
                yield bill


# ---------------------------------------------------------------- 各体系分支
def fee_labels_2008(profession: str, tax: str = "一般计税") -> tuple[dict[str, str], list[str]]:
    """2004 费用文件的行名与行序，**原文照取**（不查代号死表）。

    为什么必须现取：总键四种（M/L/K/I），同字母跨族含义完全不同——
    建筑工程 M=总造价、K=增值税（进项税额）；市政建筑 L=工程造价；明挖工程 K=总造价。
    出件层若按代号查死表，44 个「专业×计税」组合里 35 个标签会错（外援 2026-11-19 实测）。
    """
    prog = fee_program.load_program_2004(profession, tax)
    labels = {step.code: step.name for step in prog.steps}
    order = [step.code for step in prog.steps]
    return labels, order


def fee_total_name(profession: str, tax: str = "一般计税") -> str:
    """该专业费用文件里总造价那一行的原文行名（表-04 抬头/汇总行要用）。"""
    prog = fee_program.load_program_2004(profession, tax)
    step = [s for s in prog.steps if s.code == prog.total_key]
    return step[0].name if step else ""


def _price_2008(project: Project, profession: str, db_path: str | None,
                result: PriceResult, labor_price=None,
                labor_price_source: str = "") -> None:
    program = fee_program.load_program_2004(profession)
    # 行名与行序跟着结果走：出件层直接用，不必（也不许）按代号自己写死
    result.fee_labels = {step.code: step.name for step in program.steps}
    result.fee_order = [step.code for step in program.steps]
    lib = lib_for_profession(profession)
    if lib is None:
        # 原先抛裸 ValueError，而 CLI 只 catch FeeProgramError → 用户看到 Python 栈（外援 D2）。
        # 现用专用异常（D3）：出件层按 cause 分类出文案，不靠中文串匹配。
        raise UnmappedProfessionError(
            profession,
            "专业「%s」尚无定额库映射（PROFESSION_LIB 未配置）：不知道它的定额该从哪个库取，"
            "因此取不到价、也不去借别的专业的库。已配置的专业：%s。"
            % (profession, "、".join(sorted(PROFESSION_LIB))))
    labor = material = machine = ZERO
    n_quota = 0          # 挂了几条定额
    n_priced = 0         # 其中真正取到价的条数——「取到价 0 条」是判事实，不是判字符串
    con = sqlite3.connect("file:%s?mode=ro" % (db_path or DB).replace("\\", "/"), uri=True)
    try:
        for bill in _bill_loop(project):
            result.bills += 1
            for quota in bill.quotas:
                n_quota += 1
                row, hit_lib, amb = _lookup_quota_with_fallback(con, lib, quota.no)
                if amb:
                    result.ambiguous_quota.append(
                        (bill.code, quota.no, hit_lib, amb))
                    result.missing.append(
                        (bill.code, quota.no,
                         "歧义：库 %s 内同编号多行且基价不同 %s，不取任意一条"
                         % (hit_lib, "/".join(amb))))
                    result.unpriced.append(
                        (bill.code, quota.no, "ambiguous",
                         "库 %s 内同编号多行且基价不同 %s" % (hit_lib, "/".join(amb))))
                    continue
                if row is None:
                    result.missing.append((bill.code, quota.no, "定额库无此编号"))
                    result.unpriced.append((bill.code, quota.no, "not_found", "定额库无此编号"))
                    continue
                if hit_lib != lib:
                    # 跨库命中分两种（外援 2026-11-19 提，2026-11-19 落）：
                    #   ① 命中库 == 该编号前缀的归属库 → **分册分工**（建筑清单套 B5 防锈漆，
                    #      B 系定额只在装饰库），不是借价，不得压低可信度；
                    #   ② 命中库 ≠ 归属库 → 真借价。
                    owner = prefix_owner_lib(con, quota.no)
                    if owner and owner == hit_lib:
                        result.series_hits.append((bill.code, quota.no, lib, hit_lib))
                    else:
                        result.cross_lib_hits.append((bill.code, quota.no, lib, hit_lib))
                # 专业白名单（Chief 2026-11-19）：跨族才报，白名单内不报；
                # 未给白名单的专业一律「待核实」，不默认允许。
                fam = family_of(quota.no)
                allowed = PROFESSION_FAMILY_ALLOW.get(profession)
                if fam and (allowed is None or fam not in allowed):
                    result.cross_family.append(
                        (bill.code, quota.no, profession, fam,
                         "未给白名单" if allowed is None else "白名单外"))
                # `QuotaItem.qty` 已经是**定额单位量**（表-09「数量」列 × 清单量，
                # 那一列本身就是「多少个定额单位」）。所以这里**不再除单位系数**——
                # 2026-11-19 实测：A1-130 系数 1000、qty 0.14636 × 基价 339.16 = 49.64；
                # 再除 1000 得 0.05，56/56 条倍数恒等于系数，合计掉一半且不报错。
                factor = row[4]
                if factor in (None, "") or _num(factor) == ZERO:
                    # 系数不再参与除法，但「库内补零占位」这件事仍要留痕。
                    result.unit_factor_missing.append(
                        (bill.code, quota.no,
                         "定额单位系数缺源（补零占位）：量按定额单位直接采用，须核实"))
                qty = q6(_num(quota.qty))
                labor_row = _num(row[1]) * qty
                labor += labor_row
                # 分库留痕：人工单价按库不同，替换时必须逐库取倍数，不能全件一个数
                result.labor_by_lib[hit_lib] = (
                    result.labor_by_lib.get(hit_lib, ZERO) + labor_row)
                material += _num(row[2]) * qty
                machine += _num(row[3]) * qty
                n_priced += 1
    finally:
        con.close()

    # 直接工程费 A = 人工+材料+机械（2004 工料法口径）；单价措施费 B 与未计价材料 C 无源即 0，
    # 由程序里的 B1/C 行显性记 0，不在这里偷偷补数。
    #
    # 人工价差必须在这里、**费用程序求值之前**换成市场价：只改 result.labor 而不动 inputs，
    # M 一个分都不会变（2026-11-19 界面实测：抬头写着「已接」、M 仍 208,638.00）。
    result.labor_base = q2(labor)                    # 层1 定额价人工，永远保留
    labor_priced = labor
    if labor_price is not None:
        labor_priced = _apply_labor_price(result, labor_price,
                                          base_labor=result.labor_base,
                                          source=labor_price_source)
    result.labor = q2(labor_priced)
    result.material, result.machine = q2(material), q2(machine)
    inputs = {"A": q2(labor_priced + material + machine), "A1": q2(labor_priced),
              "B": ZERO, "B1": ZERO, "C": ZERO}
    outcome = fee_program.evaluate(program, inputs)
    _absorb(result, outcome)
    result.quota_count, result.priced_quotas = n_quota, n_priced
    result.status = "可用" if not result.missing_items else "费率部分缺源"


def _open_ro(path: str) -> sqlite3.Connection:
    return sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)


def _is_primary_gld(path: str) -> bool:
    return os.path.basename(path).lower() == "gld.sqlite"


def _in_2017_index(con: sqlite3.Connection, code: str) -> bool:
    try:
        return con.execute(
            "SELECT 1 FROM norm_item WHERE code=? AND series LIKE '%2017%' LIMIT 1",
            (code,),
        ).fetchone() is not None
    except sqlite3.Error:
        return False


NAME_MATCH_MIN = Decimal("0.50")
_NAME_STRIP = re.compile(r"[\s\u3000（）()【】\[\]、，,。.·:：;；\-—_/|]+")
_UNIT_ALIKE = (("m³", "m3"), ("立方米", "m3"), ("m²", "m2"), ("平方米", "m2"), ("㎡", "m2"),
               ("吨", "t"), ("kg", "kg"), ("千克", "kg"), ("米", "m"), ("个", "个"))


def _name_key(text: str) -> str:
    """名称归一：去空白/括号/标点，只留字与数字。不做同义词替换（不猜）。"""
    return _NAME_STRIP.sub("", str(text or ""))


def _unit_key(unit) -> str:
    """单位归一：m³→m3、立方米→m3、㎡→m2、吨→t，其余去标点小写。"""
    text = _NAME_STRIP.sub("", str(unit or "")).lower()
    for raw, norm in _UNIT_ALIKE:
        text = text.replace(raw, norm)
    return text


def name_similarity(source: str, official: str) -> Decimal:
    """名称相似度（字符二元组 Dice），0–1；任一侧短于 2 字返回 0。"""
    a, b = _name_key(source), _name_key(official)
    if len(a) < 2 or len(b) < 2:
        return ZERO
    gram_a = {a[i:i + 2] for i in range(len(a) - 1)}
    gram_b = {b[i:i + 2] for i in range(len(b) - 1)}
    if not gram_a or not gram_b:
        return ZERO
    return (Decimal(2 * len(gram_a & gram_b)) / Decimal(len(gram_a) + len(gram_b))).quantize(
        Decimal("0.0001"))


def _official_row_check(quota, row) -> tuple[str, str]:
    """编号命中后比名称与单位：返回 (原因码, 原文)；通过返回 ("", "")。

    这条是硬门禁（2026-11-20）：跨版本「去字母后同号」1,705 个里同名 0 个，
    编号撞上不代表同一条定额。实测清单「011503001001 镀锌钢管 (m)」挂
    「6-29 钢天窗架 (t)」名称/单位/量纲三样全不对，却照常出数（total 7,088.29）。

    口径：**可比就比，比不过就否；缺字段不否但必须留痕**（历史夹具名称/单位为空，
    一律否会把它们全打红，那不是发现缺陷，是制造噪声）。
    """
    official_name = row[8] if len(row) > 8 else ""
    official_unit = row[1] if len(row) > 1 else ""
    if (quota.name or "").strip() and (official_name or "").strip():
        sim = name_similarity(quota.name, official_name)
        if sim < NAME_MATCH_MIN:
            return ("name_mismatch",
                    "编号命中·名称不符·待核实（源件「%s」／库内「%s」·相似度 %s，不出数）"
                    % (quota.name, official_name, sim))
    if (quota.unit or "").strip() and (official_unit or "").strip():
        if _unit_key(quota.unit) != _unit_key(official_unit):
            return ("unit_missing",
                    "编号命中·单位不符·待核实（源件「%s」／库内「%s」，不出数）"
                    % (quota.unit, official_unit))
    return ("", "")


def _lookup_official_2017(con: sqlite3.Connection, code: str):
    """只读官方统一基价。parse_ok!=1 或同号多价都不出数。"""
    try:
        rows = con.execute(
            "SELECT code, unit, unit_factor, base_price, labor, material, machine, parse_ok, name "
            "FROM official_quota_2017 WHERE code=?",
            (code,),
        ).fetchall()
    except sqlite3.Error:
        return None, "no_table"
    if not rows:
        return None, "not_found"
    prices = sorted({str(r[3]) for r in rows})
    if len(prices) > 1:
        return None, "ambiguous"
    row = rows[0]
    if int(row[7] or 0) != 1:
        return None, "parse_fail"
    return row, "ok"


def _price_2013(project: Project, profession: str, db_path: str | None,
                result: PriceResult, official_db_path: str | None = None) -> None:
    """正式 2013 路径：只采用官方统一基价中 parse_ok=1 的待核实数字。"""
    gld = db_path or GLD
    official = official_db_path if official_db_path is not None else GLD_DERIVED
    n_quota = 0
    n_priced = 0
    labor = material = machine = base_sum = ZERO
    gld_con = _open_ro(gld) if os.path.isfile(gld) else None
    official_con = None
    if official and os.path.isfile(official) and not _is_primary_gld(official):
        official_con = _open_ro(official)
    try:
        for bill in _bill_loop(project):
            result.bills += 1
            for quota in bill.quotas:
                n_quota += 1
                row, kind = (None, "not_found")
                if official_con is not None:
                    row, kind = _lookup_official_2017(official_con, quota.no)
                if kind == "ok" and row is not None:
                    code, why = _official_row_check(quota, row)
                    if code:
                        # 名称/单位不符：**不进金额**，但要能定位到清单+定额+原因码
                        result.official_rejected.append((
                            quota.no,
                            "%s|%s" % (quota.name or "", quota.unit or ""),
                            "%s|%s" % ((row[8] if len(row) > 8 else "") or "", row[1] or ""),
                            why))
                        result.missing.append((bill.code, quota.no, why))
                        result.unpriced.append((bill.code, quota.no, code, why))
                        continue
                    if not (quota.name or "").strip() or not ((row[8] if len(row) > 8 else "") or "").strip():
                        result.official_unverified.append(
                            (quota.no, "名称缺一侧，无法校验，按原样放行（须人工核）"))
                    factor = row[2]
                    if factor in (None, "") or _num(factor) == ZERO:
                        result.unit_factor_missing.append(
                            (bill.code, quota.no,
                             "定额单位系数缺源（补零占位）：量按定额单位直接采用，须核实"))
                    # QuotaItem.qty 已是定额单位量，不再除单位系数（2026-11-19 与 2008 同一纪律）
                    qty = q6(_num(quota.qty))
                    base_sum += _num(row[3]) * qty
                    labor += _num(row[4]) * qty
                    material += _num(row[5]) * qty
                    machine += _num(row[6]) * qty
                    n_priced += 1
                    continue
                if kind == "parse_fail":
                    reason = "官方统一基价身份校验未通过，不采用印出数字"
                    rcode = "parse_fail"
                elif kind == "ambiguous":
                    reason = "官方统一基价同编号多行且基价不同，不取任意一条"
                    rcode = "ambiguous"
                else:
                    hit = _in_2017_index(gld_con, quota.no) if gld_con is not None else False
                    reason = (
                        "2017 序列有编号但官方统一基价未入账"
                        if hit else "不在江西2017序列"
                    )
                    rcode = "not_found"
                result.missing.append((bill.code, quota.no, reason))
                result.unpriced.append((bill.code, quota.no, rcode, reason))
    finally:
        if official_con is not None:
            official_con.close()
        if gld_con is not None:
            gld_con.close()

    rates = fee_program.load_rates_2017(profession)
    result.quota_count, result.priced_quotas = n_quota, n_priced
    result.labor_base = q2(labor)
    result.labor, result.material, result.machine = q2(labor), q2(material), q2(machine)
    outcome = fee_program.program_2017(rates, q2(labor), q2(machine), q2(material))
    _absorb(result, outcome)
    if n_priced == 0:
        # 整个体系一条官方定额价都没取到 → 每个费项都是「没算」，不是「算出来是 0」。
        if n_quota <= len(result.missing):
            result.fee_missing = set(result.fee)
        result.status = "缺定额价"
    else:
        result.status = "待核实"
        if not (result.note or "").strip():
            result.note = "官方2017统一基价（待核实，房建分册）"
        elif "待核实" not in result.note:
            result.note = "官方2017统一基价（待核实，房建分册）；" + result.note


def _price_2024(project: Project, profession: str, db_path: str | None,
                result: PriceResult) -> None:
    n_quota = 0
    for bill in _bill_loop(project):
        result.bills += 1
        for quota in bill.quotas:
            n_quota += 1
            result.missing.append((bill.code, quota.no, "2024 口径无定额序列（待核实）"))
            result.unpriced.append((bill.code, quota.no, "not_found",
                                    "2024 口径无定额序列（待核实）"))
    outcome = fee_program.program_2024(ZERO, ZERO, ZERO)
    _absorb(result, outcome)
    result.quota_count, result.priced_quotas = n_quota, 0
    result.status = "待核实"
    # 同 _price_2013：一条定额都没挂也算「没算」（见那里的注释）
    if n_quota <= len(result.missing):
        result.fee_missing = set(result.fee)


def _absorb(result: PriceResult, outcome: FeeOutcome) -> None:
    result.fee = dict(outcome.fee)
    result.total_key = outcome.total_key
    result.total_expr = outcome.total_expr
    result.missing_items = list(outcome.missing_items)
    result.empty_row_items = list(getattr(outcome, "empty_row_items", []) or [])
    result.zero_assumed = list(outcome.zero_assumed)
    result.zero_assumed_kind = classify_zero_assumed(result.zero_assumed)
    result.tax_input_missing = [n for n, k in result.zero_assumed_kind.items()
                                if k == "进项税额未取到"]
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
    result.parts = {"人工费": q2(labor), "机械费": q2(machine),
                    "定额人工费": q2(labor), "定额人工机械费": q2(labor + machine)}
    _absorb(result, outcome)
    result.fee = fee
    result.labor, result.material, result.machine = q2(labor), ZERO, q2(machine)
    # OCR 试算不得晋级为「可用」，缺项时仍保持待核实并保留 missing。
    result.status = "待核实"
    return result


def _apply_labor_price(result: "PriceResult",
                       labor_price: "tuple[Decimal, Decimal] | dict[str, tuple[Decimal, Decimal]]",
                       base_labor: Decimal | None = None,
                       source: str = "") -> Decimal:
    """把层1 人工换成市场价，回填披露字段，**返回市场价人工**（不直接改 result.labor）。

    为什么要返回值而不是自己赋值（2026-11-19 Chief 派「人工进 M」之后改的）：
    价差如果要进总造价，就必须在**费用程序求值之前**把 A1/A 换成市场价人工；
    只在算完之后改 `result.labor`，M 一点都不会动——那正是界面查到的
    「抬头说已接、M 还是 208,638.00」的成因。

    两种写法：二元组 = 全件同一倍数；字典 = 按定额库/专业系列分别取倍数。
    没给单价的库：留定额价、记 `labor_series_missing`、在 note 里点名，**不硬套别系列倍数**。
    """
    # 输入归一：二元组 = 全件同一倍数（旧签名）；字典 = 按定额库/专业系列分别取倍数
    if isinstance(labor_price, dict):
        spec = {str(k): (_num(v[0]), _num(v[1])) for k, v in labor_price.items()}
        uniform = None
    else:
        base, market = labor_price
        spec, uniform = {}, (_num(base), _num(market))

    def _factor(pair) -> Decimal:
        b, m = pair
        return (m / b) if b > ZERO else ZERO

    before = q2(base_labor if base_labor is not None else result.labor)
    src = (source or "").strip() or "来源未标注（调用方未说明是工程参数还是预设常量）"
    detail: list[str] = []
    if uniform is not None:
        if uniform[0] <= ZERO:
            result.labor_ratio = ZERO
            result.labor_note = "人工价差未生效：定额人工单价为 0/空"
            result.labor_source = "人工单价来源：%s；未生效（定额人工单价为 0/空）" % src
            return before
        factors = {"*": _factor(uniform)}
        missing = []
        after = q2(before * factors["*"])
        ratio = factors["*"]
        detail = ["定额 %s → 市场 %s（全件 ×%s）"
                  % (uniform[0], uniform[1], factors["*"].quantize(Decimal("0.000001")))]
    else:
        if not result.labor_by_lib:
            # 一件定额价都没取到：没有可放大的人工费，不编一个倍数出来
            result.labor_ratio = ZERO
            result.labor_note = "人工价差未生效：本次未取到任何定额人工费"
            result.labor_source = "人工单价来源：%s；未生效（本次未取到任何定额人工费）" % src
            return before
        missing, factors = [], {}
        for lib in sorted(result.labor_by_lib):
            pair = spec.get(lib)
            if pair is None or pair[1] <= ZERO or pair[0] <= ZERO:
                # 没给该系列的人工单价 → 留定额价，不硬套别的库的倍数
                missing.append(lib)
                continue
            factors[lib] = _factor(pair)
            detail.append("%s %s → %s（×%s）"
                          % (lib, pair[0], pair[1], factors[lib].quantize(Decimal("0.000001"))))
        raw = sum((result.labor_by_lib[lib] * factors.get(lib, Decimal("1"))
                   for lib in result.labor_by_lib), ZERO)
        after = q2(raw)
        distinct = {f for f in factors.values()}
        ratio = (distinct.pop() if len(distinct) == 1 and not missing
                 else (after / before).quantize(Decimal("0.000001")) if before > ZERO else ZERO)

    result.labor_ratio = ratio
    result.labor_diff = q2(after - before)
    result.labor_series_missing = sorted(missing)
    parts = ["%s ×%s" % (lib, factors[lib].quantize(Decimal("0.000001")))
             for lib in sorted(factors) if lib != "*"]
    if uniform is not None:
        parts = ["全件 ×%s" % factors["*"].quantize(Decimal("0.000001"))]
    miss_note = ("；未给人工单价的系列：%s（留定额价、未套倍数）" % "、".join(missing)
                 if missing else "")
    result.labor_note = ("人工价差已接入：%s，人工费 %s → %s，差额 %s；材料/机械未接"
                         "（逐项替换，规则未定）%s"
                         % ("，".join(parts), before, after, result.labor_diff, miss_note))
    result.labor_source = ("人工单价来源：%s；%s，人工费 %s → %s"
                           % (src, "，".join(detail) if detail else "未生效", before, after))
    return after


def price_project(
    project: Project,
    *,
    system_id: str,
    profession: str,
    db_path: str | None = None,
    official_db_path: str | None = None,
    labor_price: "tuple[Decimal, Decimal] | dict[str, tuple[Decimal, Decimal]] | None" = None,
    labor_price_source: str = "",
) -> PriceResult:
    """按体系组价。清单、定额、费用程序必须同属一套，否则 raise。

    `labor_price` 两种写法：
      - `(定额人工单价, 市场人工单价)`：**全件同一倍数**（旧签名，保留兼容）；
      - `{定额库: (定额单价, 市场单价)}`：**按定额库/专业系列分别取倍数**，
        例 `LABOR_PRICE_SERIES`（tj2005 23.5→60、zs2005 33.5→73）。
    两种都**只乘人工费**，材料/机械/含量/挂接一律不动。

    为什么必须支持分系列（2026-11-19 实测）：人工单价不是一个数——建筑走综合工日 23.5→60，
    装饰走装饰人工 33.5→73。用单一 2.5532 会把装饰行多算 17.17%，nas 本件 +700.96。
    没给单价的库不套倍数、留定额价并记 `labor_series_missing`。

    `labor_price_source`：这批人工单价**从哪来**（如「按件：InfoPriceDesc.xml」
    或「预设常量 LABOR_PRICE_SERIES」）。引擎不猜来源，调用方不写就记「来源未标注」。
    它是披露字段，不进金额——目的只有一个：别让下一个人以为选了某套体系就自带 64/78。
    """
    system = get_system(system_id)          # 未知体系 → UnknownSystemError
    bound = getattr(project, "system_id", None)
    if bound and bound != system_id:
        raise MixedSystemError(
            "工程已绑定体系 %s，不能按 %s 组价（不覆盖、不混算）。" % (bound, system_id))
    if system_id == "jx-2024-pending":
        project.status = "待核实"

    result = PriceResult(profession=profession, system_id=system_id,
                         status=system.status, total_key=system.total_key)
    try:
        if system_id in ("jx-2008-2004", "jx-2013-2004"):
            # 两套都走 2004 取价路径（jx-2013-2004 = 2013 清单 + 2004 定额，混合口径）
            # 价差在费用程序求值**之前**换进 A1/A（否则 M 不动）
            _price_2008(project, profession, db_path, result, labor_price=labor_price,
                        labor_price_source=labor_price_source)
        elif system_id == "jx-2013-2017":
            _price_2013(project, profession, db_path, result,
                        official_db_path=official_db_path)
        else:
            _price_2024(project, profession, db_path, result)
    except FeeProgramError as exc:
        result.status = "费率缺源"
        result.note = str(exc)
        raise
    if labor_price is not None and system_id not in ("jx-2008-2004", "jx-2013-2004"):
        # 2017/2024 取不到定额价，人工费恒为 0 → 这里只会得到「未生效」，不会编一个倍数
        result.labor = _apply_labor_price(result, labor_price, source=labor_price_source)
        # 出件层（表-04 抬头）靠 result.price_diff_note() 自动切换披露口径：
        # 方法始终有值、且会随接线进度变真话；界面侧那条自毁开关就验这个串。
    problems = check_fee_keys(system_id, result.fee)
    if problems:
        # 键空间混用是体系级错误：直接失败，不返回一个「看起来能对账」的结果
        result.status = "体系混用"
        raise FeeProgramError("；".join(problems))
    # 未挂套法的清单：一条定额都没有。与「挂了取不到价」分开记（门禁 2 的落点）
    result.missing_unmapped = [b.code for b in _bill_loop(project) if not b.quotas]
    return result
