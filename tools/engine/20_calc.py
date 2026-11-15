# -*- coding: utf-8 -*-
"""P0 计算引擎 PoC：江西省 2017 费用定额口径（定额计价 + 清单计价 + 结算审核对账）。

口径来源（原文已结构化，见 out/engine/fee2017_xlsx_dump.txt）：
  * 表 T06 分部分项综合单价及单价措施计算程序（人工费/材料费/机具费/企业管理费/利润）
  * 表 T07 清单计价单位工程费用计算程序（分部分项/单价措施/总价措施/其他/规费/税金）
  * 表 T08 定额计价程序（分部分项/单价措施/其他/总价措施/管理费/利润/价差/规费/税金）
  * 表 T01/T02 总价措施费率、T03 管理费+附加税+利润、T04 规费、T05 税金
  * 说明：各项费用（不含规费）以"定额人工费"或"定额人工费+定额机械费"为基数；
         规费以"定额人工费+定额机械费"为基数；定额计价"价差只计取税金"。
保留口径：逐步四舍五入(RoundHalfUp)到 2 位小数，合计=已四舍五入各项之和（可复算、逐步留痕）。
复现：& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\20_calc.py
产出：out\\engine\\samples_result.json
"""
import json
import pathlib
from dataclasses import dataclass, field, asdict
from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN
from typing import List, Optional

BASE = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = BASE / "out" / "engine"
PARAM_FILE = pathlib.Path(__file__).resolve().parent / "engine_params.json"

# ---------------------------------------------------------------- 参数开关（02 §10 的 8 条待核实）
_DEFAULT_PARAMS = {
    "综合单价舍入": "四舍五入",
    "分包费_扣除": 0.0,
    "清单综合单价_含附加税": True,
    "计税方式": "一般计税",
    "总价措施_取值方式": "费率程序",
    "清单版本": "2013",
    "园林特殊程序": "内置",
    "未计价材料_估价项目": "单列C项",
}


def load_params():
    """读 engine_params.json 的「开关」节；缺文件/缺键取默认。默认值 = 现行口径。"""
    vals = dict(_DEFAULT_PARAMS)
    meta = {}
    if PARAM_FILE.exists():
        raw = json.loads(PARAM_FILE.read_text(encoding="utf-8"))["开关"]
        for k, spec in raw.items():
            vals[k] = spec.get("值", vals.get(k))
            meta[k] = {"值": vals[k], "状态": spec.get("状态", "recorded"),
                       "依据": spec.get("依据", ""), "影响": spec.get("影响", "")}
    else:
        for k, v in vals.items():
            meta[k] = {"值": v, "状态": "applied(默认)", "依据": "", "影响": ""}
    return vals, meta


PARAMS, PARAMS_META = load_params()
if PARAMS["计税方式"] != "一般计税":
    raise SystemExit("计税方式=%r 未接入：简易计税程序在 费率文件_简易计税.GSP（加密，未解），"
                     "按纪律不猜数；保持 一般计税 或先解出该程序。" % PARAMS["计税方式"])
ROUND_MODE = ROUND_HALF_UP if PARAMS["综合单价舍入"] == "四舍五入" else ROUND_DOWN


def r2(x) -> float:
    """舍入到 2 位；方向由参数「综合单价舍入」决定（默认 ROUND_HALF_UP，不用银行家舍入）。"""
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_MODE))


def r4(x) -> float:
    return float(Decimal(str(x)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


# ---------------------------------------------------------------- 费率（江西 2017）

@dataclass
class RateSet:
    name: str
    base_kind: str          # "人工费" 或 "人工费+机械费"
    safety: float           # 安全文明环保费 %
    temp_facility: float    # 临时设施费 %
    other_total: float      # 其他总价措施费 %
    manage: float           # 企业管理费 %
    surtax: float           # 附加税（一般计税并入管理费）%
    profit: float           # 利润 %
    social: float           # 社会保险费 %
    housing: float          # 住房公积金 %
    sewage: float           # 工程排污费 %
    tax: float              # 增值税率 %


# 房建（建筑工程）— T01/T02/T03/T04；附加税取"在市区"1.84%
FANGJIAN = RateSet(
    name="建筑工程（房建装饰）",
    base_kind="人工费",
    safety=9.43, temp_facility=4.04, other_total=4.16,
    manage=23.29, surtax=1.84, profit=15.99,
    social=13.11, housing=3.32, sewage=0.17,
    tax=9.00,
)
# 市政建筑工程 — 供对照，不参与本样例
SHIZHENG = RateSet(
    name="市政建筑工程",
    base_kind="人工费",
    safety=6.73, temp_facility=2.89, other_total=6.88,
    manage=25.35, surtax=2.84, profit=23.81,
    social=12.32, housing=3.12, sewage=0.16,
    tax=9.00,
)

# ---------------------------------------------------------------- 费用程序注册表（按工程挂库选费率）
# 口径：不同工程挂不同定额库（GBQ7 参数 normDBID=2595 / bqDBID=3693 只是本机模板工程的），
# 费率必须按工程自身的 NormDBSerialID/normDBID/bqDBID 从注册表选，不写死。
FEE_REG_FILE = pathlib.Path(__file__).resolve().parent / "fee_programs.json"


def load_fee_registry():
    if not FEE_REG_FILE.exists():
        raise SystemExit("缺费用程序注册表：%s" % FEE_REG_FILE)
    return json.loads(FEE_REG_FILE.read_text(encoding="utf-8"))["程序"]


FEE_REGISTRY = load_fee_registry()


def resolve_fee_program(serial_id, norm_db_id, bq_db_id):
    """按工程挂库返回 (RateSet, 元信息)。找不到就报错，不猜费率。"""
    key = "%s:%s:%s" % (serial_id, norm_db_id, bq_db_id)
    reg = FEE_REGISTRY.get(key)
    if reg is None:
        raise SystemExit("费用程序注册表里没有 %s；先补 tools\\engine\\fee_programs.json" % key)
    if not reg.get("费率"):
        raise SystemExit("费用程序 %s 状态=%s，费率未解，不猜数"
                         % (key, reg.get("状态", "")))
    r = reg["费率"]
    rs = RateSet(
        name=reg.get("费率集名") or reg["名称"],
        base_kind=reg["基数"],
        safety=r["安全文明环保费"], temp_facility=r["临时设施费"],
        other_total=r["其他总价措施费"],
        manage=r["企业管理费"], surtax=r["附加税"], profit=r["利润"],
        social=r["社会保险费"], housing=r["住房公积金"], sewage=r["工程排污费"],
        tax=r["增值税"],
    )
    meta = {"key": key, "名称": reg["名称"], "专业": reg["专业"],
            "依据": reg["依据"], "工程参数出处": reg.get("工程参数出处", ""),
            "状态": reg.get("状态", "")}
    return rs, meta


# 本样例工程挂的是「江西2017序列定额 + 24清单接口V4.0」（见 fee_programs.json）
PROJECT_IDS = {"serial_id": "JiangXi2017", "norm_db_id": 2595, "bq_db_id": 3693}
SAMPLE_RATES, SAMPLE_FEE_META = resolve_fee_program(**PROJECT_IDS)


# ---------------------------------------------------------------- 数据模型（内存版）

@dataclass
class Consumption:
    """一条消耗量：类别 人工/材料/机械，名称，数量，单价（元），单位。"""
    kind: str
    name: str
    qty: float
    price: float
    unit: str = ""
    note: str = ""

    @property
    def amount(self) -> float:
        return r2(self.qty * self.price)


@dataclass
class NormItem:
    """定额子目：编号、名称、单位、定额工程量、消耗量明细。"""
    code: str
    name: str
    unit: str
    qty: float
    consumptions: List[Consumption]

    def cost(self):
        labor = r2(sum(c.amount for c in self.consumptions if c.kind == "人工"))
        mat = r2(sum(c.amount for c in self.consumptions if c.kind == "材料"))
        mach = r2(sum(c.amount for c in self.consumptions if c.kind == "机械"))
        return {"人工费": labor, "材料费": mat, "机械费": mach,
                "定额基价": r2(labor + mat + mach)}

    @property
    def labor(self) -> float:
        return self.cost()["人工费"]

    @property
    def machinery(self) -> float:
        return self.cost()["机械费"]

    @property
    def base_price(self) -> float:
        return self.cost()["定额基价"]

    @property
    def total(self) -> float:
        """组合价 = 工程量 × 定额基价。"""
        return r2(self.qty * self.base_price)


@dataclass
class BoqItem:
    """清单项：编码/名称/单位/清单工程量 + 组价定额子目。"""
    code: str
    name: str
    unit: str
    qty: float
    norms: List[NormItem]
    features: str = ""

    def parts(self, rates: RateSet, manage_extra_surtax: bool = True):
        """按 T06 算综合单价（以清单工程量为分母）。

        口径（与广联达/GB50500 一致）：综合单价=组价合价/清单量（2 位），
        清单合价=清单工程量×综合单价（2 位）；两者差额记入「组价差」供对账告警。
        """
        labor = r2(sum(n.qty * n.cost()["人工费"] for n in self.norms))
        mat = r2(sum(n.qty * n.cost()["材料费"] for n in self.norms))
        mach = r2(sum(n.qty * n.cost()["机械费"] for n in self.norms))
        base = labor if rates.base_kind == "人工费" else r2(labor + mach)
        mrate = rates.manage + (rates.surtax if manage_extra_surtax else 0.0)
        manage = r2(base * mrate / 100.0)
        profit = r2(base * rates.profit / 100.0)
        grouped = r2(labor + mat + mach + manage + profit)      # 组价合价
        unit_price = r2(grouped / self.qty) if self.qty else 0.0  # 综合单价（展示）
        amount = r2(self.qty * unit_price)                     # 清单合价（按综合单价）
        return {"人工费": labor, "材料费": mat, "机械费": mach,
                "管理费基数": base, "管理费率": r4(mrate),
                "企业管理费": manage, "利润基数": base, "利润率": rates.profit,
                "利润": profit, "组价合价": grouped, "综合单价": unit_price,
                "合价": amount, "组价差": r2(amount - grouped)}

    def totals(self, rates: RateSet) -> dict:
        p = self.parts(rates)
        return {"合价": p["合价"], "综合单价": p["综合单价"],
                "人工费": p["人工费"], "机械费": p["机械费"]}


@dataclass
class Step:
    """一道取费步骤的留痕。"""
    no: str
    name: str
    basis_desc: str
    base: Optional[float]
    rate: Optional[float]
    amount: float
    formula: str


# ---------------------------------------------------------------- 定额计价（T08）

def quota_pricing(items: List[NormItem], unit_measures: List[NormItem], other_items: List[dict],
                  price_diff: List[dict], rates: RateSet, surtax_in_manage: bool = True) -> dict:
    steps: List[Step] = []
    fbfx = r2(sum(i.total for i in items))
    djcs = r2(sum(i.total for i in unit_measures))
    other = r2(sum(o["amount"] for o in other_items))
    labor1 = r2(sum(i.qty * i.labor for i in items))
    mach1 = r2(sum(i.qty * i.machinery for i in items))
    labor3 = r2(sum(i.qty * i.labor for i in unit_measures))
    mach3 = r2(sum(i.qty * i.machinery for i in unit_measures))

    steps.append(Step("一", "分部分项工程费", "Σ(工程量×定额基价)", None, None, fbfx,
                      " + ".join("%s×%.2f" % (i.code, i.base_price) for i in items)))
    steps.append(Step("1", "其中：定额人工费", "Σ(工日消耗量×单价)", None, None, labor1, ""))
    steps.append(Step("2", "其中：定额机械费", "Σ(台班消耗量×单价)", None, None, mach1, ""))
    steps.append(Step("二", "单价措施费", "Σ(工程量×定额基价)", None, None, djcs, ""))
    steps.append(Step("3", "其中：定额人工费", "", None, None, labor3, ""))
    steps.append(Step("4", "其中：定额机械费", "", None, None, mach3, ""))
    steps.append(Step("三", "其他项目费", "Σ(暂列金额+计日工+总承包服务费)", None, None, other,
                      " + ".join("%s %.2f" % (o["name"], o["amount"]) for o in other_items)))

    base_labor_only = r2(labor1 + labor3)
    base_labor_mach = r2(labor1 + mach1 + labor3 + mach3)
    base = base_labor_only if rates.base_kind == "人工费" else base_labor_mach
    base_desc = "[(1)+(3)] 定额人工费" if rates.base_kind == "人工费" else "[(1)+(2)+(3)+(4)] 定额人工费+机械费"
    steps.append(Step("基数", "计费基数", base_desc, base, None, base, ""))

    cs_parts = []
    for label, rate in (("安全文明环保费", rates.safety), ("临时设施费", rates.temp_facility),
                        ("其他总价措施费", rates.other_total)):
        amt = r2(base * rate / 100.0)
        cs_parts.append((label, rate, amt))
    total_cs = r2(sum(a for _, _, a in cs_parts))
    for label, rate, amt in cs_parts:
        steps.append(Step("四", "总价措施费·" + label, base_desc, base, rate, amt,
                          "%.2f×%.2f%%" % (base, rate)))
    steps.append(Step("四", "总价措施费 小计", "", None, None, total_cs, "三项之和"))

    mrate = rates.manage + (rates.surtax if surtax_in_manage else 0.0)
    manage = r2(base * mrate / 100.0)
    profit = r2(base * rates.profit / 100.0)
    steps.append(Step("五", "企业管理费", base_desc + "，一般计税含附加税", base, r4(mrate), manage,
                      "%.2f×(%.2f%%+%.2f%%)" % (base, rates.manage, rates.surtax)))
    steps.append(Step("六", "利润", base_desc, base, rates.profit, profit,
                      "%.2f×%.2f%%" % (base, rates.profit)))

    diff_total = r2(sum(d["qty"] * d["diff"] for d in price_diff))
    for d in price_diff:
        steps.append(Step("七", "人材机价差·" + d["name"], "数量×价差（只计取税金）",
                          d["qty"], d["diff"], r2(d["qty"] * d["diff"]),
                          "%.4f×%.2f" % (d["qty"], d["diff"])))
    steps.append(Step("七", "人材机价差 小计", "只计取税金，不计管理费/利润/规费", None, None,
                      diff_total, ""))

    gf_base = base_labor_mach
    social = r2(gf_base * rates.social / 100.0)
    housing = r2(gf_base * rates.housing / 100.0)
    sewage = r2(gf_base * rates.sewage / 100.0)
    gf = r2(social + housing + sewage)
    steps.append(Step("八", "规费·社会保险费", "[(1)+(2)+(3)+(4)] 定额人工费+机械费", gf_base,
                      rates.social, social, "%.2f×%.2f%%" % (gf_base, rates.social)))
    steps.append(Step("八", "规费·住房公积金", "", gf_base, rates.housing, housing, ""))
    steps.append(Step("八", "规费·工程排污费", "", gf_base, rates.sewage, sewage, ""))
    steps.append(Step("八", "规费 小计", "", None, None, gf, "三项之和"))

    pretax = r2(fbfx + djcs + other + total_cs + manage + profit + diff_total + gf)
    tax_base = r2(pretax - float(PARAMS["分包费_扣除"]))
    tax = r2(tax_base * rates.tax / 100.0)
    total = r2(pretax + tax)
    steps.append(Step("九", "税金", "(一)…(八) 之和-分包费，×税率", tax_base, rates.tax, tax,
                      "%.2f×%.2f%%" % (tax_base, rates.tax)))
    steps.append(Step("十", "工程总造价", "(一)+(二)+…+(九)", None, None, total, ""))

    return {
        "模式": "定额计价",
        "费率集": rates.name,
        "计税": "一般计税",
        "基数类型": rates.base_kind,
        "明细": {
            "分部分项工程费": fbfx, "单价措施费": djcs, "其他项目费": other,
            "总价措施费": total_cs,
            "总价措施费明细": {l: {"费率": r, "金额": a} for l, r, a in cs_parts},
            "企业管理费": manage, "企业管理费率": r4(mrate), "利润": profit,
            "人材机价差": diff_total, "规费": gf,
            "规费明细": {"社会保险费": social, "住房公积金": housing, "工程排污费": sewage},
            "税前造价": pretax, "税金": tax, "工程总造价": total,
        },
        "基数": {"分部分项定额人工费": labor1, "分部分项定额机械费": mach1,
                 "单价措施定额人工费": labor3, "单价措施定额机械费": mach3,
                 "计费基数": base, "规费基数": gf_base},
        "步骤": [asdict(s) for s in steps],
    }


# ---------------------------------------------------------------- 清单计价（T06+T07）

def boq_pricing(boq: List[BoqItem], unit_measures: List[BoqItem], other_items: List[dict],
                rates: RateSet, surtax_in_manage: bool = True) -> dict:
    steps: List[Step] = []
    fbfx = 0.0
    labor1 = mach1 = 0.0
    for b in boq:
        p = b.parts(rates, surtax_in_manage)
        fbfx = r2(fbfx + p["合价"])
        labor1 = r2(labor1 + p["人工费"])
        mach1 = r2(mach1 + p["机械费"])
        steps.append(Step("一", "清单 %s %s" % (b.code, b.name), "综合单价×清单工程量",
                          b.qty, p["综合单价"], p["合价"],
                          "%.2f×%.2f" % (b.qty, p["综合单价"])))
        steps.append(Step("1", "  其中定额人工费", "Σ组价人工费", None, None, p["人工费"], ""))
        steps.append(Step("2", "  其中定额机械费", "", None, None, p["机械费"], ""))
    steps.append(Step("一", "分部分项工程量清单计价合计", "Σ(清单工程量×综合单价)", None, None,
                      fbfx, ""))

    djcs = 0.0
    labor3 = mach3 = 0.0
    for b in unit_measures:
        p = b.parts(rates, surtax_in_manage)
        djcs = r2(djcs + p["合价"])
        labor3 = r2(labor3 + p["人工费"])
        mach3 = r2(mach3 + p["机械费"])
        steps.append(Step("二", "单价措施 %s %s" % (b.code, b.name), "综合单价×工程量",
                          b.qty, p["综合单价"], p["合价"], ""))
    steps.append(Step("二", "单价措施项目清单计价合计", "Σ", None, None, djcs, ""))

    other = r2(sum(o["amount"] for o in other_items))
    steps.append(Step("四", "其他项目清单计价合计", "Σ", None, None, other,
                      " + ".join("%s %.2f" % (o["name"], o["amount"]) for o in other_items)))

    base = r2(labor1 + labor3) if rates.base_kind == "人工费" else r2(labor1 + mach1 + labor3 + mach3)
    base_desc = "[(1)+(3)] 定额人工费" if rates.base_kind == "人工费" else "[(1)+(2)+(3)+(4)]"
    cs_parts = []
    for label, rate in (("安全文明环保费", rates.safety), ("临时设施费", rates.temp_facility),
                        ("其他总价措施费", rates.other_total)):
        cs_parts.append((label, rate, r2(base * rate / 100.0)))
    total_cs = r2(sum(a for _, _, a in cs_parts))
    for label, rate, amt in cs_parts:
        steps.append(Step("三", "总价措施·" + label, base_desc, base, rate, amt, ""))
    steps.append(Step("三", "总价措施项目清单计价合计", "", None, None, total_cs, ""))

    gf_base = r2(labor1 + mach1 + labor3 + mach3)
    social = r2(gf_base * rates.social / 100.0)
    housing = r2(gf_base * rates.housing / 100.0)
    sewage = r2(gf_base * rates.sewage / 100.0)
    gf = r2(social + housing + sewage)
    steps.append(Step("五", "规费·社会保险费", "[(1)+(2)+(3)+(4)]", gf_base, rates.social, social, ""))
    steps.append(Step("五", "规费·住房公积金", "", gf_base, rates.housing, housing, ""))
    steps.append(Step("五", "规费·工程排污费", "", gf_base, rates.sewage, sewage, ""))
    steps.append(Step("五", "规费 小计", "", None, None, gf, "三项之和"))

    pretax = r2(fbfx + djcs + total_cs + other + gf)
    tax_base = r2(pretax - float(PARAMS["分包费_扣除"]))
    tax = r2(tax_base * rates.tax / 100.0)
    total = r2(pretax + tax)
    steps.append(Step("六", "税金", "[(一)+…+(五)]-分包费，×税率", tax_base, rates.tax, tax, ""))
    steps.append(Step("七", "工程总造价", "(一)+…+(六)", None, None, total, ""))

    return {
        "模式": "清单计价",
        "费率集": rates.name,
        "计税": "一般计税",
        "基数类型": rates.base_kind,
        "明细": {
            "分部分项工程费": fbfx, "单价措施项目费": djcs, "总价措施项目费": total_cs,
            "总价措施明细": {l: {"费率": r, "金额": a} for l, r, a in cs_parts},
            "其他项目费": other, "规费": gf,
            "规费明细": {"社会保险费": social, "住房公积金": housing, "工程排污费": sewage},
            "税前造价": pretax, "税金": tax, "工程总造价": total,
        },
        "基数": {"分部分项定额人工费": labor1, "分部分项定额机械费": mach1,
                 "单价措施定额人工费": labor3, "单价措施定额机械费": mach3,
                 "计费基数": base, "规费基数": gf_base},
        "步骤": [asdict(s) for s in steps],
    }


# ---------------------------------------------------------------- 样例数据

def sample1_quota() -> dict:
    """样例1：定额计价（房建，一般计税，市区），3 个分部分项子目 + 1 个单价措施。"""
    items = [
        NormItem("A1-12", "人工挖沟槽土方", "100m3", 5.00, [
            Consumption("人工", "综合工日", 24.50, 80.00, "工日"),
            Consumption("材料", "水", 0.20, 3.50, "m3"),
        ]),
        NormItem("A4-2", "现浇混凝土独立基础 C30", "10m3", 20.00, [
            Consumption("人工", "综合工日", 12.00, 80.00, "工日"),
            Consumption("材料", "C30 商品混凝土", 10.15, 420.00, "m3"),
            Consumption("材料", "水", 2.00, 3.50, "m3"),
            Consumption("机械", "混凝土振捣器", 0.62, 45.00, "台班"),
        ]),
        NormItem("A9-1", "钢筋制作安装 HRB400", "t", 12.50, [
            Consumption("人工", "综合工日", 8.50, 80.00, "工日"),
            Consumption("材料", "HRB400 钢筋", 1.02, 3980.00, "t"),
            Consumption("机械", "钢筋切断机", 0.12, 120.00, "台班"),
        ]),
    ]
    unit_measures = [
        NormItem("A12-1", "综合脚手架", "100m2", 10.00, [
            Consumption("人工", "综合工日", 6.00, 80.00, "工日"),
            Consumption("材料", "钢管及扣件摊销（以元表示）", 1.00, 57.00, "元"),
        ]),
    ]
    other = [{"name": "暂列金额", "amount": 50000.00},
             {"name": "计日工", "amount": 8000.00},
             {"name": "总承包服务费", "amount": 0.00}]
    price_diff = [
        {"name": "人工价差", "qty": 528.75, "diff": 15.00},      # 528.75 工日×(95-80)
        {"name": "HRB400 钢筋价差", "qty": 12.75, "diff": 70.00},  # 12.75t×(4050-3980)
        {"name": "C30 混凝土价差", "qty": 203.00, "diff": 20.00},  # 203m3×(440-420)
    ]
    return {"name": "样例1·定额计价·房建单位工程",
            "data": quota_pricing(items, unit_measures, other, price_diff, SAMPLE_RATES),
            "input": {"items": [asdict(i) for i in items],
                      "unit_measures": [asdict(i) for i in unit_measures],
                      "other_items": other, "price_diff": price_diff,
                      "rates": SAMPLE_RATES.__dict__}}


def sample2_boq() -> dict:
    """样例2：清单计价（房建，一般计税），2 个分部分项清单 + 1 个单价措施清单。"""
    boq = [
        BoqItem("010101001001", "平整场地", "m2", 2000.00, [
            NormItem("A1-1", "人工平整场地", "100m2", 20.00, [
                Consumption("人工", "综合工日", 2.45, 80.00, "工日"),
            ]),
        ], features="土壤类别：一、二类土"),
        BoqItem("010401001001", "独立基础 C30", "m3", 200.00, [
            NormItem("A4-2", "现浇混凝土独立基础 C30", "10m3", 20.00, [
                Consumption("人工", "综合工日", 12.00, 80.00, "工日"),
                Consumption("材料", "C30 商品混凝土", 10.15, 420.00, "m3"),
                Consumption("材料", "水", 2.00, 3.50, "m3"),
                Consumption("机械", "混凝土振捣器", 0.62, 45.00, "台班"),
            ]),
        ], features="混凝土种类：C30 商品混凝土"),
    ]
    unit_measures = [
        BoqItem("011702001001", "基础模板", "m2", 400.00, [
            NormItem("A12-31", "混凝土模板（基础）", "10m2", 40.00, [
                Consumption("人工", "综合工日", 1.20, 80.00, "工日"),
                Consumption("材料", "木模板", 0.35, 1800.00, "m3"),
                Consumption("机械", "圆锯机", 0.08, 45.00, "台班"),
            ]),
        ], features="模板类型：木模板"),
    ]
    other = [{"name": "暂列金额", "amount": 30000.00},
             {"name": "计日工", "amount": 5000.00}]
    return {"name": "样例2·清单计价·房建单位工程",
            "data": boq_pricing(boq, unit_measures, other, SAMPLE_RATES,
                                surtax_in_manage=bool(PARAMS["清单综合单价_含附加税"])),
            "input": {"boq": [{"code": b.code, "name": b.name, "unit": b.unit, "qty": b.qty,
                               "norms": [asdict(n) for n in b.norms]} for b in boq],
                      "unit_measures": [{"code": b.code, "name": b.name, "unit": b.unit,
                                         "qty": b.qty,
                                         "norms": [asdict(n) for n in b.norms]}
                                        for b in unit_measures],
                      "other_items": other, "rates": SAMPLE_RATES.__dict__}}


# ---------------------------------------------------------------- 结算审核对账

def audit_glodon_export(path: pathlib.Path) -> dict:
    """样例3：对广联达导出 Excel 做复算对账（合价、合计、汇总表、编码合法性）。"""
    import openpyxl
    import re
    wb = openpyxl.load_workbook(str(path), data_only=True)
    ws = wb["分部分项工程量清单计价表"]
    rows = []
    header_row = 3
    for r in range(4, ws.max_row + 1):
        code = ws.cell(row=r, column=2).value
        if ws.cell(row=r, column=1).value in ("合计", None) or not code:
            continue
        qty = ws.cell(row=r, column=6).value or 0
        price = ws.cell(row=r, column=7).value or 0
        amount = ws.cell(row=r, column=8).value or 0
        rows.append({"row": r, "seq": ws.cell(row=r, column=1).value,
                     "code": str(code), "name": ws.cell(row=r, column=3).value,
                     "unit": ws.cell(row=r, column=5).value,
                     "qty": float(qty), "price": float(price), "amount": float(amount),
                     "note": ws.cell(row=r, column=9).value or ""})
    code_ok = re.compile(r"^(\d{12}|\d{2}B\d{3})$")
    checks = []
    sum_amount = 0.0
    sum_recalc = 0.0
    for x in rows:
        recalc = r2(x["qty"] * x["price"])
        ok_amt = abs(recalc - x["amount"]) <= 0.01
        ok_code = bool(code_ok.match(x["code"]))
        sum_amount = r2(sum_amount + x["amount"])
        sum_recalc = r2(sum_recalc + recalc)
        checks.append({"行": x["row"], "序号": x["seq"], "编码": x["code"], "名称": x["name"],
                       "工程量": x["qty"], "综合单价": x["price"], "导出合价": x["amount"],
                       "复算合价": recalc, "合价差": r2(x["amount"] - recalc),
                       "合价复算": "通过" if ok_amt else "不符",
                       "编码合法": "通过" if ok_code else "不符",
                       "单价为0": "是" if x["price"] == 0 else "",
                       "工程量为负": "是" if x["qty"] < 0 else "",
                       "原备注": x["note"]})

    declared_total = None
    for r in range(4, ws.max_row + 1):
        if ws.cell(row=r, column=1).value == "合计":
            declared_total = float(ws.cell(row=r, column=8).value or 0)
    ws2 = wb["单位工程造价汇总表"]
    summary = {}
    for r in range(3, ws2.max_row + 1):
        name = ws2.cell(row=r, column=2).value
        if not name:
            continue
        summary[name] = {"计算基础": ws2.cell(row=r, column=3).value,
                         "费率": ws2.cell(row=r, column=4).value,
                         "金额": float(ws2.cell(row=r, column=5).value or 0)}
    fbfx = summary.get("分部分项工程费", {}).get("金额", 0.0)
    cs = summary.get("措施项目费", {}).get("金额", 0.0)
    gf = summary.get("规费", {}).get("金额", 0.0)
    tax = summary.get("增值税", {}).get("金额", 0.0)
    total = summary.get("单位工程造价合计", {}).get("金额", 0.0)
    tax_recalc = r2((fbfx + cs + gf) * 0.09)
    total_recalc = r2(fbfx + cs + gf + tax)

    return {
        "模式": "结算审核（对广联达导出 Excel 复算）",
        "源文件": str(path),
        "分部分项": {
            "条数": len(rows),
            "导出合计": declared_total,
            "合价列求和": sum_amount,
            "按量价复算合计": sum_recalc,
            "合计差(导出-合价列)": r2((declared_total or 0) - sum_amount),
            "明细": checks,
        },
        "汇总表": {
            "导出": summary,
            "增值税复算": tax_recalc,
            "增值税差": r2(tax - tax_recalc),
            "单位工程造价复算": total_recalc,
            "总造价差": r2(total - total_recalc),
        },
        "审核口径": "只对能复算项确认金额；编码非法/单价为0/负工程量项列待核实，不直接审减",
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    s1 = sample1_quota()
    s2 = sample2_boq()
    glodon = pathlib.Path(r"D:\审计业务\_分析工作\2026-停车场竣工图\_cad_out\审核_20261106\_selftest\广联达导出_合成样例_非真实工程数据.xlsx")
    s3 = audit_glodon_export(glodon) if glodon.exists() else {"模式": "结算审核", "状态": "样例文件不存在，待核实"}

    result = {"samples": [s1, s2, s3],
              "rates_source": "C:\\Users\\admin\\Documents\\deepseek-harness\\default-workspace\\sjms-re\\out\\江西省2017费用定额（结构化）.xlsx 表T01/T02/T03/T04/T06/T07/T08",
              "rounding": "逐步 RoundHalfUp 到 2 位；合计=已舍入各项之和"}
    (OUT / "samples_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
    # 参数开关留痕：默认值下 samples_result.json 保持不变（哈希可复现），改开关才影响数字
    resolved = {
        "params_file": str(PARAM_FILE),
        "round_mode": "ROUND_HALF_UP" if ROUND_MODE is ROUND_HALF_UP else "ROUND_DOWN",
        "开关": PARAMS_META,
        "生效": {k: v["值"] for k, v in PARAMS_META.items()
                 if str(v["状态"]).startswith("applied")},
        "只记录未接入": [k for k, v in PARAMS_META.items()
                        if not str(v["状态"]).startswith("applied")],
        "工程挂库": SAMPLE_FEE_META,
        "note": "默认值等于 02-计算引擎规格.md 现行口径；改 engine_params.json 后重跑本脚本即可对比差异",
    }
    (OUT / "params_resolved.json").write_text(
        json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8")
    # 控制台摘要
    for s in (s1, s2):
        d = s["data"]["明细"]
        print("=" * 90)
        print(s["name"])
        for k in ("分部分项工程费", "单价措施费", "单价措施项目费", "总价措施费", "总价措施项目费",
                  "其他项目费", "企业管理费", "利润", "人材机价差", "规费", "税前造价", "税金",
                  "工程总造价"):
            if k in d:
                print("  %-14s %14.2f" % (k, d[k]))
        print("  基数:", s["data"]["基数"])
    print("=" * 90)
    print("样例3 结算审核")
    print("  条数", s3["分部分项"]["条数"], "导出合计", s3["分部分项"]["导出合计"],
          "合价列求和", s3["分部分项"]["合价列求和"],
          "按量价复算", s3["分部分项"]["按量价复算合计"])
    print("  汇总表导出", s3["汇总表"]["导出"])
    print("  增值税复算", s3["汇总表"]["增值税复算"], "总造价复算", s3["汇总表"]["单位工程造价复算"])
    for c in s3["分部分项"]["明细"]:
        flag = []
        if c["合价复算"] != "通过":
            flag.append("合价不符%+.2f" % c["合价差"])
        if c["编码合法"] != "通过":
            flag.append("编码非法")
        if c["单价为0"]:
            flag.append("单价0")
        if c["工程量为负"]:
            flag.append("负工程量")
        if flag:
            print("  R%-2d %-14s %s" % (c["行"], c["编码"], "；".join(flag)))
    print("结果文件:", OUT / "samples_result.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
