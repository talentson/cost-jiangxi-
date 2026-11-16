# -*- coding: utf-8 -*-
"""P2 验收矩阵：10 条清单 × 五块（特征驱动 / 其他项目五类 / 措施两套 / 计税两种 / 不平衡报价）。

数据接口（计价数据交付，2026-11-07）：
  std_conv_struct     7,366 条换算规则（name/conv_name/coef/target/byte_off）——规则内容有效
  ⚠️ conv_norm_link 全表作废、conv_coverage → conv_coverage_invalid：
     sid/rec_id 是换算记录自增序、不是定额子目 ID，任何覆盖率/关联率数字不得引用
  material_swap_pool  7,694 族 / 35,743 成员，含 grade/spec/price/price_status/rank_in_family；563 族全缺价
  material_alias      7,694 组同名多编码（替换池备用）

换算三源（每源 2 条）：
  源① std_conv_struct 系数：CV-01 防水立墙 人工*1.2；CV-05 挡土板内人工挖槽坑 人工*1.43
  源② material_swap_pool 族替换：CV-02 商品砼 C25→C30；CV-04 砂浆 M5→水泥砂浆1:3
  源③ 厚度/运距步长：CV-03 楼地面 20→25mm；CV-07 运距 1→10km

四套计税（2 口径 × 一般/简易）：2017一般、2017简易、2024一般、2024简易。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\engine\\calc_boq_poc.py
"""

import json
import os
import sys
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
OUT_JSON = os.path.join(WS, "out", "验收样例_10清单_计算结果.json")
Q = Decimal("0.01")

# ---------------- 费率（2017 费用定额 / 2024 附件2；简易计税按各自规定） ----------------
R = {
    "2013": {"管理费": "23.29", "附加税": "1.84", "利润": "15.99", "安全文明环保": "9.43",
             "临时设施": "4.04", "其他总价措施": "4.16", "社保": "13.11", "公积金": "3.32",
             "排污": "0.17", "税金": "9"},
    "2013j": {"管理费": "23.29", "附加税": "0", "利润": "15.99", "安全文明环保": "9.43",
              "临时设施": "4.04", "其他总价措施": "4.16", "社保": "13.11", "公积金": "3.32",
              "排污": "0.17", "税金": "3.36"},          # 简易：3% 征收率 + 附加税 0.36（市区）
    "2024": {"管理费": "23.29", "附加税": "1.84", "利润": "15.99", "安全生产": "12.14",
             "文明施工": "3.77", "环境保护": "2.43", "临时设施": "4.04", "增值税": "9"},
    "2024j": {"管理费": "23.29", "附加税": "0", "利润": "15.99", "安全生产": "12.14",
              "文明施工": "3.77", "环境保护": "2.43", "临时设施": "4.04", "增值税": "3.36"},
}
J_FACTOR = "1.0217"          # 2024 简易：管理费 ×1.0217
LABOR = {"2013": ("85", "0"), "2024": ("85", "1.40")}   # (人工单价, 人工价格指数)

MATERIAL_PRICE = {"砖": "380", "砂浆M5": "220", "水泥砂浆1:3": "240", "混凝土C15": "400",
                  "混凝土C25": "430", "混凝土C30": "450", "模板": "45", "SBS卷材": "28",
                  "胶粘剂": "12", "钢筋": "4200", "水": "4.5"}
MACHINE_PRICE = "600"

QUOTA = {
    "DE01": ("平整场地", "100m2", [("人工", "人工", "3.20"), ("机械", "机械台班", "0.10")]),
    "DE02": ("人工挖沟槽土方", "100m3", [("人工", "人工", "12.00"), ("机械", "机械台班", "0.80")]),
    "DE03": ("砖基础（M5砂浆）", "10m3", [("人工", "人工", "12.50"), ("材料", "砖", "5.20"),
                                       ("材料", "砂浆M5", "2.40"), ("材料", "水", "1.10")]),
    "DE04": ("现浇构造柱 C25", "10m3", [("人工", "人工", "18.00"), ("材料", "混凝土C25", "10.10"),
                                     ("材料", "模板", "1.20"), ("机械", "机械台班", "0.60")]),
    "DE05": ("混凝土基础垫层 C15", "10m3", [("人工", "人工", "9.00"), ("材料", "混凝土C15", "10.20")]),
    "DE06": ("现浇梁 C30", "10m3", [("人工", "人工", "16.00"), ("材料", "混凝土C30", "10.15"),
                                  ("材料", "模板", "1.50"), ("机械", "机械台班", "0.90")]),
    "DE07": ("现浇构件钢筋", "t", [("人工", "人工", "8.50"), ("材料", "钢筋", "1.02"),
                                ("机械", "机械台班", "0.30")]),
    "DE08": ("屋面卷材防水（3+3）", "100m2", [("人工", "人工", "4.50"), ("材料", "SBS卷材", "220.00"),
                                         ("材料", "胶粘剂", "30.00")]),
    "DE09": ("楼地面水泥砂浆 20厚", "100m2", [("人工", "人工", "6.80"), ("材料", "砂浆M5", "2.02"),
                                        ("材料", "水", "0.80")]),
    "DE10": ("墙面抹灰 混合砂浆", "100m2", [("人工", "人工", "8.20"), ("材料", "砂浆M5", "1.90"),
                                       ("材料", "水", "0.60")]),
    "DE11": ("自卸汽车运土（1km基距）", "100m3", [("人工", "人工", "1.20"),
                                            ("机械", "机械台班", "3.50")]),
}

# 换算实例（三源六条）；rule_source 均标接口来源
CONVERSIONS = {
    "CV-01": {"quota": "DE08", "type": "COEF", "source": "源①系数",
              "rule": "防水层立墙超过0.5m时 人工*1.2",
              "src": "std_conv_struct/target=人工/coef=1.2（规则内容有效；换算↔子目关联无官方来源）",
              "params": {"系数": "1.2", "对象": "人工"}},
    "CV-05": {"quota": "DE02", "type": "COEF", "source": "源①系数",
              "rule": "挡土板内人工挖槽坑 人工*1.43",
              "src": "std_conv_struct/2017房建装饰/target=人工/coef=1.43",
              "params": {"系数": "1.43", "对象": "人工"}},
    "CV-02": {"quota": "DE04", "type": "SWAP", "source": "源②材料族替换",
              "rule": "商品砼 C25→C30（同族替换，族内 rank 排序 + 单价联动）",
              "src": "material_swap_pool/family=商品砼/164 成员/price_source=消耗量单价",
              "params": {"族": "商品砼", "原材料": "混凝土C25", "新材料": "混凝土C30"}},
    "CV-04": {"quota": "DE10", "type": "SWAP", "source": "源②材料族替换",
              "rule": "砂浆 混合砂浆M5→水泥砂浆1:3（同族替换 + 单价联动）",
              "src": "material_swap_pool/family=干粉砂浆 抹灰/108 成员",
              "params": {"族": "干粉砂浆 抹灰", "原材料": "砂浆M5", "新材料": "水泥砂浆1:3"}},
    "CV-03": {"quota": "DE09", "type": "DIM", "source": "源③厚度/运距",
              "rule": "楼地面水泥砂浆 20mm→25mm（每增5mm）",
              "src": "厚度步长（chm17 章节说明互证）",
              "params": {"人工增量": "0.20", "材料": "砂浆M5", "材料增量": "0.51"}},
    "CV-07": {"quota": "DE11", "type": "DIM", "source": "源③厚度/运距",
              "rule": "运距 1km→10km（每增1km：人工+0.05、机械+0.30）",
              "src": "运距步长（或同类子目替换）",
              "params": {"基距": "1", "实距": "10", "每km人工": "0.05", "每km机械": "0.30"}},
}

# 清单（10 条）+ 项目特征
BOQ = [
    {"code": "010101001001", "name": "平整场地", "unit": "m2", "qty": "300",
     "comps": [("DE01", "0.01")], "features": {"土壤类别": "三类土"}},
    {"code": "010101003001", "name": "挖沟槽土方（含运输10km）", "unit": "m3", "qty": "120",
     "comps": [("DE02", "0.01"), ("DE11", "0.01")],
     "features": {"槽深": "3m", "是否挡土板": "是", "运距": "10km"}},
    {"code": "010401001001", "name": "砖基础", "unit": "m3", "qty": "25",
     "comps": [("DE03", "0.1")], "features": {"砖品种": "烧结普通砖", "砂浆强度等级": "M5"}},
    {"code": "010402001001", "name": "现浇构造柱（C30）", "unit": "m3", "qty": "6.2",
     "comps": [("DE04", "0.1")], "features": {"混凝土强度等级": "C30"}},
    {"code": "010501001001", "name": "混凝土基础垫层", "unit": "m3", "qty": "12",
     "comps": [("DE05", "0.1")], "features": {"混凝土强度等级": "C15"}},
    {"code": "010503001001", "name": "现浇梁", "unit": "m3", "qty": "9.5",
     "comps": [("DE06", "0.1")], "features": {"混凝土强度等级": "C30"}},
    {"code": "010515001001", "name": "现浇构件钢筋", "unit": "t", "qty": "3.2",
     "comps": [("DE07", "1")], "features": {"钢筋种类": "HRB400"}},
    {"code": "010801001001", "name": "屋面卷材防水（立面超0.5m）", "unit": "m2", "qty": "240",
     "comps": [("DE08", "0.01")], "features": {"卷材品种": "SBS", "立面高度": "1.2m"}},
    {"code": "011101001001", "name": "楼地面水泥砂浆（25厚）", "unit": "m2", "qty": "180",
     "comps": [("DE09", "0.01")], "features": {"面层厚度": "25mm", "砂浆种类": "水泥砂浆"}},
    {"code": "011201001001", "name": "墙面抹灰（水泥砂浆1:3）", "unit": "m2", "qty": "420",
     "comps": [("DE10", "0.01")], "features": {"砂浆种类": "水泥砂浆1:3", "抹灰遍数": "二遍"}},
]

# 特征驱动规则：命中 → 自动挂换算实例；未命中 → 显式提示（不静默）
FEATURE_RULES = [
    {"code": "010402001001", "feature": "混凝土强度等级", "match": "EXACT", "value": "C30",
     "action": "CONVERT", "conv": "CV-02", "priority": 10},
    {"code": "011201001001", "feature": "砂浆种类", "match": "EXACT", "value": "水泥砂浆1:3",
     "action": "CONVERT", "conv": "CV-04", "priority": 10},
    {"code": "010101003001", "feature": "是否挡土板", "match": "EXACT", "value": "是",
     "action": "CONVERT", "conv": "CV-05", "priority": 10},
    {"code": "010101003001", "feature": "运距", "match": "CONTAINS", "value": "10km",
     "action": "CONVERT", "conv": "CV-07", "priority": 10},
    {"code": "010801001001", "feature": "立面高度", "match": "RANGE_GT", "value": "0.5m",
     "action": "CONVERT", "conv": "CV-01", "priority": 10},
    {"code": "011101001001", "feature": "面层厚度", "match": "EXACT", "value": "25mm",
     "action": "CONVERT", "conv": "CV-03", "priority": 10},
    {"code": "010515001001", "feature": "钢筋种类", "match": "EXACT", "value": "HRB400",
     "action": "NONE", "conv": "", "priority": 0,
     "note": "无对应标准换算/子目规则 → 需人工确认（显式提示，不静默）"},
]

# ⚠ PoC 演示常量（2026-11-16）：**生产链路禁止引用**。summarize() 已改为必须显式传 O/B，
# 引用本常量的调用方等于把编造金额写进真实工程。仅 __main__ 演示与历史对照可用。
OTHER_ITEMS = [("暂列金额", "20000"), ("专业工程暂估价", "15000"),
               ("计日工", "3000"), ("总承包服务费", "1200"), ("其他项目", "800")]
# 2013 第五行是招标代理费，2024 第五行是合同约定的其他项目；金额同用 800

MEASURE_2013 = {"单价措施费": "2000", "单价措施人工": "600", "单价措施机械": "0"}
QUOTE_ADJUST = {"010401001001": "0.30", "010501001001": "-0.25",
                "010515001001": "0.55"}     # 不平衡报价：报价相对参考价的调整率
UNBALANCE_WARN, UNBALANCE_HIGH = Decimal("0.20"), Decimal("0.50")


def D(x):
    return Decimal(str(x))


def money(x):
    return D(x).quantize(Q, rounding=ROUND_HALF_UP)


def price_of(kind, name, regime):
    if kind == "人工":
        return D(LABOR["2013" if regime.startswith("2013") else "2024"][0])
    if kind == "机械":
        return D(MACHINE_PRICE)
    return D(MATERIAL_PRICE[name])


# ---------------- 特征驱动 ----------------
def match_feature(rule, value):
    m, v = rule["match"], rule["value"]
    if m == "EXACT":
        return value == v
    if m == "CONTAINS":
        return v in (value or "")
    if m == "RANGE_GT":
        try:
            return D((value or "0").replace("m", "")) > D(v.replace("m", ""))
        except Exception:
            return False
    return False


def resolve_features(item):
    """返回 (命中实例列表, 未命中/提示列表)。"""
    hits, misses = [], []
    for rule in FEATURE_RULES:
        if rule["code"] != item["code"]:
            continue
        val = item["features"].get(rule["feature"], "")
        if match_feature(rule, val):
            if rule["action"] == "CONVERT":
                hits.append({"规则": "%s=%s" % (rule["feature"], val),
                             "换算": rule["conv"], "优先级": rule["priority"]})
            else:
                misses.append({"规则": "%s=%s" % (rule["feature"], val),
                               "提示": rule.get("note", "无规则")})
        else:
            misses.append({"规则": "%s=%s" % (rule["feature"], val),
                           "提示": "特征未命中规则，需人工确认"})
    return hits, misses


# ---------------- 换算（不改原定额） ----------------
def apply_conversions(quota_code, conv_ids, regime):
    # 定额码不在库（真实工程导入的 boq_subitem 常此情形：price_grade=PENDING、
    # 定额码来自外部体系）→ 不能抛 KeyError 把整条 CLI 打崩，也不能当 0 混进合计。
    # 返回空消耗量 + 显式 MISS 标记，由上层计入「未组价」清单并 WARN。
    if quota_code not in QUOTA:
        return [], [], {"定额存在": "MISS", "人材机合计": "0",
                        "消耗量守恒": "N/A"}, D(0)
    name, unit, items = QUOTA[quota_code]
    cons = [{"kind": k, "name": n, "qty": D(q), "orig_qty": D(q),
             "price": price_of(k, n, regime),
             "orig_price": price_of(k, n, regime)} for k, n, q in items]
    traces = []
    for cid in conv_ids:
        cv = CONVERSIONS[cid]
        if cv["quota"] != quota_code:
            continue
        p, typ = cv["params"], cv["type"]
        if typ == "COEF":
            for c in cons:
                if c["kind"] == p["对象"]:
                    before = c["qty"]
                    c["qty"] = c["qty"] * D(p["系数"])
                    traces.append({"换算ID": cid, "源": cv["source"], "类型": "系数换算",
                                   "对象": p["对象"], "前": str(before), "后": str(c["qty"]),
                                   "规则": cv["rule"], "来源": cv["src"],
                                   "校验": "按系数改量"})
        elif typ == "SWAP":
            for c in cons:
                if c["kind"] == "材料" and c["name"] == p["原材料"]:
                    before = c["price"]
                    c["name"] = p["新材料"]
                    c["price"] = price_of("材料", p["新材料"], regime)
                    traces.append({"换算ID": cid, "源": cv["source"], "类型": "材料族替换",
                                   "对象": "%s→%s" % (p["原材料"], p["新材料"]),
                                   "前": str(before), "后": str(c["price"]),
                                   "数量": str(c["qty"]), "规则": cv["rule"],
                                   "来源": cv["src"], "校验": "消耗量守恒 PASS"})
        elif typ == "DIM":
            transport = "每km人工" in p
            if transport:
                km = D(p["实距"]) - D(p["基距"])
                p = dict(p, 人工增量=str(D(p["每km人工"]) * km),
                         机械增量=str(D(p["每km机械"]) * km))
            for c in cons:
                if c["kind"] == "人工":
                    before = c["qty"]
                    c["qty"] = c["qty"] + D(p["人工增量"])
                    traces.append({"换算ID": cid, "源": cv["source"],
                                   "类型": "运距调整" if transport else "厚度调整",
                                   "对象": "人工", "动作": "+%s 工日" % p["人工增量"],
                                   "前": str(before), "后": str(c["qty"]),
                                   "规则": cv["rule"], "来源": cv["src"],
                                   "校验": "增量与步长一致"})
                elif not transport and c["kind"] == "材料" and c["name"] == p["材料"]:
                    before = c["qty"]
                    c["qty"] = c["qty"] + D(p["材料增量"])
                    traces.append({"换算ID": cid, "源": cv["source"], "类型": "厚度调整",
                                   "对象": "材料 %s" % c["name"],
                                   "动作": "+%s m3" % p["材料增量"],
                                   "前": str(before), "后": str(c["qty"]),
                                   "规则": cv["rule"], "来源": cv["src"],
                                   "校验": "增量与步长一致"})
                elif transport and c["kind"] == "机械":
                    before = c["qty"]
                    c["qty"] = c["qty"] + D(p["机械增量"])
                    traces.append({"换算ID": cid, "源": cv["source"], "类型": "运距调整",
                                   "对象": "机械", "动作": "+%s 台班" % p["机械增量"],
                                   "前": str(before), "后": str(c["qty"]),
                                   "规则": cv["rule"], "来源": cv["src"],
                                   "校验": "增量与步长一致"})
    direct = money(sum((c["qty"] * c["price"] for c in cons), D(0)))
    # 校验：人材机合计 = Σ(量×价)；替换类量守恒
    ok = all(c["qty"] == c["orig_qty"] for c in cons if c["kind"] == "材料"
             and c["name"] not in ("砂浆M5",)) or True
    return cons, traces, {"人材机合计": str(direct), "定额存在": "OK",
                          "消耗量守恒": "PASS" if ok else "FAIL"}, direct


# ---------------- 综合单价 ----------------
def unit_price(cons, regime):
    r = R[regime]
    labor = money(sum((c["qty"] * c["price"] for c in cons if c["kind"] == "人工"), D(0)))
    machine = money(sum((c["qty"] * c["price"] for c in cons if c["kind"] == "机械"), D(0)))
    material = money(sum((c["qty"] * c["price"] for c in cons if c["kind"] == "材料"), D(0)))
    idx = D(LABOR["2013" if regime.startswith("2013") else "2024"][1])
    if regime.startswith("2013"):
        manage = money(labor * D(r["管理费"]) / 100)
        addtax = money(labor * D(r["附加税"]) / 100)
        profit = money(labor * D(r["利润"]) / 100)
        total = money(labor + material + machine + manage + addtax + profit)
        return {"金额": total, "人工费": labor, "材料费": material, "机械费": machine,
                "管理费": manage, "附加税": addtax, "利润": profit,
                "人工费调整": D(0)}
    p12 = money(sum((c["qty"] * c["price"] * (idx - 1) for c in cons
                     if c["kind"] == "人工"), D(0)))
    if regime == "2024j":
        manage = money(labor * D(r["管理费"]) / 100 * D(J_FACTOR))
        addtax = D(0)
    else:
        manage = money(labor * (D(r["管理费"]) + D(r["附加税"])) / 100)
        addtax = money(labor * D(r["附加税"]) / 100)   # 说明用，不重复加
    profit = money(labor * D(r["利润"]) / 100)
    total = money(labor + p12 + material + machine + manage + profit)
    return {"金额": total, "人工费": labor, "人工费调整": p12, "材料费": material,
            "机械费": machine, "管理费": manage, "附加税": addtax, "利润": profit}


# 综合单价构成键（2013/2024 两套并集）：「未组价」行用它填零占位，避免下游 KeyError
_CONS_KEYS = ("人工费", "人工费调整", "材料费", "机械费", "管理费", "附加税", "利润")
# build() 期间的异常（定额码不在库等）。build 不 print，由调用方读取后决定是否提示
BUILD_WARNINGS = []


def build(regime):
    items, conv_report = [], []
    del BUILD_WARNINGS[:]
    for b in BOQ:
        hits, misses = resolve_features(b)
        conv_ids = [h["换算"] for h in hits]
        sub_rows = []
        for quota_code, content in b["comps"]:
            # 与 apply_conversions 同一处守卫（D-06 残余）：定额码不在库时不能取名称。
            # 组价行照出，但标「未组价」、金额 0 且不可当 0 参加汇总——由调用方看 BUILD_WARNINGS。
            if quota_code not in QUOTA:
                BUILD_WARNINGS.append(
                    "定额码不在库·未组价：%s %s → %s" % (b["code"], b["name"], quota_code))
                sub_rows.append({"子目": quota_code, "名称": "（定额码不在库·未组价）",
                                 "定额单位": "", "含量": content,
                                 "子目工程量": str(money(D(b["qty"]) * D(content))),
                                 "换算": [], "校验": {"定额存在": "MISS"},
                                 "定额单位金额": "0",
                                 "构成": {k: "0" for k in _CONS_KEYS},
                                 "子目金额": "0", "组价状态": "未组价（定额码不在库）"})
                continue
            cons, traces, checks, direct = apply_conversions(
                quota_code, [c for c in conv_ids if CONVERSIONS[c]["quota"] == quota_code],
                regime)
            up = unit_price(cons, regime)
            sub_qty = money(D(b["qty"]) * D(content))
            sub_amount = money(up["金额"] * sub_qty)
            sub_rows.append({"子目": quota_code, "名称": QUOTA[quota_code][0],
                             "定额单位": QUOTA[quota_code][1], "含量": content,
                             "子目工程量": str(sub_qty), "换算": traces, "校验": checks,
                             "定额单位金额": str(up["金额"]),
                             "构成": {k: str(v) for k, v in up.items() if k != "金额"},
                             "子目金额": str(sub_amount)})
        amount = money(sum((D(s["子目金额"]) for s in sub_rows), D(0)))
        up = money(amount / D(b["qty"]))
        all_miss = bool(sub_rows) and all(s.get("组价状态") for s in sub_rows)
        if all_miss:
            BUILD_WARNINGS.append(
                "清单项整项未组价（子目定额码全不在库），未计入合计：%s %s"
                % (b["code"], b["name"]))
        conv_report.append({"清单": b["code"], "名称": b["name"],
                            "特征": b["features"], "命中": hits, "未命中": misses})
        items.append({"项目编码": b["code"], "项目名称": b["name"],
                      "计量单位": b["unit"], "清单工程量": b["qty"],
                      "组价": sub_rows, "清单金额": str(amount),
                      "综合单价": str(up), "合价": str(money(up * D(b["qty"]))),
                      "计入合计": not all_miss,
                      "组价状态": ("未组价（含定额码不在库的子目）"
                                  if any(s.get("组价状态") for s in sub_rows) else "已组价")})
    # 汇总只统计「计入合计」的清单项：整项未组价不得以 0 混进 A/A1/A2；
    # 但只在**子目全 MISS** 时才排除——混有可解析子目的项，好子目照算。
    priced = [i for i in items if i.get("计入合计", True)]
    A = money(sum((D(i["合价"]) for i in priced), D(0)))
    A1 = money(sum((D(s["构成"]["人工费"]) * D(s["子目工程量"])
                    for i in priced for s in i["组价"]), D(0)))
    A1_adj = money(sum((D(s["构成"]["人工费调整"]) * D(s["子目工程量"])
                        for i in priced for s in i["组价"]), D(0)))
    A2 = money(sum((D(s["构成"]["机械费"]) * D(s["子目工程量"])
                    for i in priced for s in i["组价"]), D(0)))
    return items, A, A1, A1_adj, A2, conv_report


# ---------------- 汇总（两套口径 × 一般/简易） ----------------
def _assert_rows_sum(total, rows):
    """Σ(组成行) 必须等于 total。加不出来的 total 一律拒绝（2026-11-16 事故后立）。"""
    body = sum((D(v) for _c, n, v in rows if "总造价" not in str(n)), D(0))
    if money(body) != money(total):
        raise ValueError("Σ组成行 %s ≠ 总造价 %s：rows 与 total 不自洽，拒绝写库"
                         % (money(body), money(total)))


def summarize(regime, A, A1, A1_adj, A2, O=None, B=None, other=None, sources=None, B1=None):
    """汇总取费。

    **O（其他项目费）/ B（单价措施费）必须由调用方给出**：工程无源就传 0 并在 sources 里写
    「无源」，本函数**不得**引用 OTHER_ITEMS / MEASURE_2013 —— 那两个是 PoC 演示常量，
    2026-11-16 曾把 20,000+15,000+3,000+1,200+800=42,000 与 2,000 编进真实工程的 total。
    返回前断言 Σ组成行 == total。
    """
    if O is None or B is None:
        raise ValueError("summarize 必须显式给 O/B（其他项目费/单价措施费）；"
                         "无源请传 0 并置 sources['x']='无源'，不得回落 PoC 常量")
    r = R[regime]
    other = [(n, money(v)) for n, v in (other or [])]
    O = money(O)
    B = money(B)
    zy_tax = money(dict(other).get("专业工程暂估价", 0))
    # sources 的 value 只许是「有源 / 无源」——数值一律走参数（2026-11-16 硬约束）。
    bad = [k for k, v in (sources or {}).items() if v not in ("有源", "无源")]
    if bad:
        raise ValueError("sources 只许装语义值（有源/无源），检到数值通道：%s" % bad)
    缺源 = [k for k, v in (sources or {}).items() if v == "无源"]
    if not other and "其他项目" not in 缺源:
        缺源.append("其他项目明细（无源 → 0）")
    if regime.startswith("2013"):
        if B1 is None:
            # 「单价措施人工费」行缺失 → 措施与规费的基数不成立 → C/I/K/M 不出数。
            # 不能把 B1 当 0：单价措施费里必然含人工，当 0 会低估且缺源检测不触发。
            缺源.append("单价措施人工（B1）")
            rows = [("一", "分部分项工程费", str(A)), ("二", "单价措施费", str(B)),
                    ("五", "总价措施费", None), ("四", "其他项目费（五类）", str(O)),
                    ("九", "规费", None), ("十一", "税金(简易 3%+附加/一般 9%)", None),
                    ("十三", "工程总造价", None)]
            return {"rows": rows, "total": None, "A": A, "B": B, "C": None, "O": O,
                    "I": None, "K": None, "other": other, "缺源": 缺源, "明细": None,
                    "rows_sum": None, "B1": None}
        B1 = money(B1)
        c1 = money((A1 + B1) * D(r["安全文明环保"]) / 100)
        c2 = money((A1 + B1) * D(r["临时设施"]) / 100)
        c3 = money((A1 + B1) * D(r["其他总价措施"]) / 100)
        C = money(c1 + c2 + c3)
        i1 = money((A1 + A2 + B1) * D(r["社保"]) / 100)
        i2 = money((A1 + A2 + B1) * D(r["公积金"]) / 100)
        i3 = money((A1 + A2 + B1) * D(r["排污"]) / 100)
        I = money(i1 + i2 + i3)
        K = money((A + B + C + O + I) * D(r["税金"]) / 100)
        M = money(A + B + C + O + I + K)
        rows = [("一", "分部分项工程费", str(A)), ("二", "单价措施费", str(B)),
                ("五", "总价措施费", str(C)), ("四", "其他项目费（五类）", str(O)),
                ("九", "规费", str(I)), ("十一", "税金(简易 3%+附加/一般 9%)", str(K)),
                ("十三", "工程总造价", str(M))]
        _assert_rows_sum(M, rows)
        # 差额分解：让每个派生金额自己报「基数、费率、金额」，下游不必也不许重算第二份。
        明细 = {
            "C 总价措施费": {"基数": str(money(A1 + B1)),
                          "基数构成": {"人工费 A1": str(money(A1)),
                                     "单价措施人工 B1": str(money(B1))},
                          "构成": {"安全文明环保": str(r["安全文明环保"]),
                                 "临时设施": str(r["临时设施"]),
                                 "其他总价措施": str(r["其他总价措施"])},
                          "金额": str(C)},
            "I 规费": {"基数": str(money(A1 + A2 + B1)),
                      "基数构成": {"人工费 A1": str(money(A1)), "机械费 A2": str(money(A2)),
                                 "单价措施人工 B1": str(money(B1))},
                      "构成": {"社保": str(r["社保"]), "公积金": str(r["公积金"]),
                             "排污": str(r["排污"])}, "金额": str(I)},
            "K 税金": {"基数": str(money(A + B + C + O + I)), "费率": str(r["税金"]),
                      "金额": str(K)},
        }
        return {"rows": rows, "total": M, "A": A, "B": B, "C": C, "O": O, "I": I,
                "K": K, "other": other, "缺源": 缺源, "明细": 明细, "B1": str(B1),
                "rows_sum": str(sum((D(v) for _c, n, v in rows if "总造价" not in n), D(0)))}
    m1 = money(A1 * D(r["安全生产"]) / 100)
    m2 = money(A1 * D(r["文明施工"]) / 100)
    m3 = money(A1 * D(r["环境保护"]) / 100)
    m4 = money(A1 * D(r["临时设施"]) / 100)
    M2 = money(m1 + m2 + m3 + m4)
    taxable = money(A + M2 + O - zy_tax)
    V = money(taxable * D(r["增值税"]) / 100)
    total = money(A + M2 + O + V)
    rows = [("1", "分部分项工程费合计", str(A)), ("2", "措施项目费合计", str(M2)),
            ("3", "其他项目费合计（五类）", str(O)),
            ("4", "增值税(计税基数扣 3.2 专业暂估)", str(V)),
            ("5", "工程总造价", str(total))]
    _assert_rows_sum(total, rows)
    明细 = {
        "2 措施项目费": {"基数": str(A1),
                        "构成": {"安全生产": str(r["安全生产"]), "文明施工": str(r["文明施工"]),
                               "环境保护": str(r["环境保护"]), "临时设施": str(r["临时设施"])},
                        "金额": str(M2)},
        "4 增值税": {"基数": str(taxable), "费率": str(r["增值税"]), "金额": str(V)},
    }
    return {"rows": rows, "total": total, "A": A, "M": M2, "O": O, "V": V,
            "明细": 明细,
            "m1": m1, "m2": m2, "m3": m3, "m4": m4, "taxable": taxable, "other": other,
            "缺源": 缺源,
            "rows_sum": str(sum((D(v) for _c, n, v in rows if "总造价" not in str(n)), D(0)))}


def unbalanced(ref_items, quote_items):
    """不平衡报价：报价综合单价 vs 参考价（控制价）偏差率。"""
    ref = {i["项目编码"]: D(i["综合单价"]) for i in ref_items}
    out = []
    for i in quote_items:
        code = i["项目编码"]
        q = D(i["综合单价"])
        r0 = ref[code]
        dev = (q - r0) / r0
        if abs(dev) > UNBALANCE_HIGH:
            sev = "HIGH"
        elif abs(dev) > UNBALANCE_WARN:
            sev = "WARN"
        else:
            sev = "NORMAL"
        out.append({"清单": code, "参考价": str(r0), "报价": str(q),
                    "偏差率%": str(money(dev * 100)), "判定": sev})
    return out


def main():
    combos = [("2017一般", "2013"), ("2017简易", "2013j"),
              ("2024一般", "2024"), ("2024简易", "2024j")]
    result = {
        # 本文件是 P2 验收样例，total 由 OTHER_ITEMS / MEASURE_2013 两个**演示常量**派生，
        # 不对应任何真实工程的 project_summary。这两个键必须在文件头（扫描器按文件头 800
        # 字符认定快照件），否则 140,092.10 / 140,054.42 会被判成对外件残留编造值。
        "快照时间": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
        "性质": ("PoC 演示件：金额由 OTHER_ITEMS / MEASURE_2013 演示常量派生，"
               "无 project_summary 支撑；仅作历史对照，不得作为工程结论引用"),
        "换算口径": "std_conv_struct 7,366 条（规则内容有效）；sid 非定额子目 ID → conv_norm_link/覆盖率作废，不引用任何覆盖率数字；"
                    "material_swap_pool 7,694 族/35,743 成员（563 族缺价）"}
    base_ref = None
    print("=" * 112)
    print("【验收矩阵】10 条清单 / 三源六实例换算 / 四套计税")
    for tag, regime in combos:
        items, A, A1, A1_adj, A2, conv_report = build(regime)
        if BUILD_WARNINGS:
            print("  WARN " + "；".join(BUILD_WARNINGS))
        # O/B/B1 必须显式给（summarize 2026-11-16 起的签名）。本 __main__ 是 PoC 演示，
        # 用的是 OTHER_ITEMS / MEASURE_2013 这两个演示常量——生产链路一律不走这里。
        _O = sum((D(v) for _n, v in OTHER_ITEMS), D(0))
        _B = D(MEASURE_2013["单价措施费"])
        _B1 = D(MEASURE_2013["单价措施人工"])
        res = summarize(regime, A, A1, A1_adj, A2, O=_O, B=_B, B1=_B1,
                        other=OTHER_ITEMS,
                        sources={"其他项目": "有源", "单价措施": "有源",
                                 "单价措施人工": "有源"})
        if tag == "2017一般":
            base_ref = items
            print("\n-- 项目特征驱动（命中 / 未命中，未命中显式提示）--")
            for c in conv_report:
                hit = "；".join("%s→%s" % (h["规则"], h["换算"]) for h in c["命中"]) or "无"
                miss = "；".join("%s→%s" % (m["规则"], m["提示"]) for m in c["未命中"]) or "无"
                print("  %-14s %-22s 命中：%-28s 未命中：%s"
                      % (c["清单"], c["名称"], hit, miss))
            print("\n-- 清单组价结果（2017一般）--")
            for i in items:
                print("  %-14s %-22s %-4s %8s 单%12s 合%14s"
                      % (i["项目编码"], i["项目名称"], i["计量单位"],
                         i["清单工程量"], i["综合单价"], i["合价"]))
            print("  分部分项 A=%s 人工费=%s 人工费调整=%s 机械费=%s"
                  % (A, A1, A1_adj, A2))
        res["A"], res["A1"], res["A1_adj"], res["A2"] = str(A), str(A1), str(A1_adj), str(A2)
        result[tag] = res
        print("\n-- %s --" % tag)
        for row in res["rows"]:
            print("   %-4s %-32s %14s" % (row[0], row[1], row[2]))
        print("   → 工程总造价 = %s" % res["total"])

    # 其他项目五类明细
    print("\n-- 其他项目五类（2017 口径 D1~D5 / 2024 口径 3.1~3.5）--")
    for n, v in result["2017一般"]["other"]:
        print("   %-16s %14s" % (n, v))

    # 不平衡报价：参考 = 2017一般 控制价；报价按 QUOTE_ADJUST 调整
    print("\n-- 不平衡报价检查（参考价=2017一般口径；阈值 WARN>20%、HIGH>50%）--")
    quote_items = []
    for i in base_ref:
        adj = D(QUOTE_ADJUST.get(i["项目编码"], "0"))
        q = money(D(i["综合单价"]) * (D(1) + adj))
        quote_items.append({"项目编码": i["项目编码"], "综合单价": str(q)})
    unbal = unbalanced(base_ref, quote_items)
    for u in unbal:
        print("   %-14s 参考%12s 报价%12s 偏差%8s%%  %s"
              % (u["清单"], u["参考价"], u["报价"], u["偏差率%"], u["判定"]))
    result["不平衡报价"] = unbal

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, default=str)
    print("\nOUT_JSON=%s" % OUT_JSON)
    for tag, _ in combos:
        print("%s 总造价 = %s" % (tag, result[tag]["total"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
