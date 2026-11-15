# -*- coding: utf-8 -*-
"""未匹配归因与单位换算（Chief 2026-11-11 六类枚举）。

六类（固定，不再用「无此材料」）：
  信息价确无此项 / 品目不同 / 规格档不符 / 单位需换算 / 非材料项（其他材料费·人工·机械）/ 沥青族排除

换算分层（先过品目闸门，再谈单位）：
  允许 t↔kg（1000）、m³↔L（1000），且**品目同一 + 规格档一致**；
  禁止 m³↔t、m²↔m³、块↔m² 等跨量纲（需密度/厚度/规格，硬换会放大误差）。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import info_price as IP  # noqa: E402

R_NO_ITEM = "信息价确无此项"
R_DIFF_ITEM = "品目不同"
R_SPEC = "规格档不符"
R_UNIT = "单位需换算"
R_NONMAT = "非材料项"
R_ASPHALT = "沥青族排除"
R_UNIT_DERIVE = "单位可换算·需规格推导"
R_UNIT_NO = "单位不可换算"

NONMAT_UNITS = ("元", "%", "项", "万元")
NONMAT_KEYS = ("其他材料费", "材料费调整", "人工费调整", "机械费", "主材费",
               "综合工日", "人工", "机械台班")
SPEC_TIER_VALUES = ("综合", "", "综合价", "不分规格")
RULE_REG = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "out", "info_price", "换算规则.json")
LCS_SAME_ITEM = 0.60      # 品目同一闸门（先过这道，再谈规格/单位）


def load_rules(path=RULE_REG):
    """换算规则登记表：只有登记且系数非空才允许算。"""
    if not os.path.isfile(path):
        return []
    import json
    with open(path, encoding="utf-8") as f:      # 读失败必须抛：空表=「不可换算」，方向危险
        d = json.load(f)
    return [r for r in d.get("规则", []) if r.get("系数")]


def find_rule(name, u_from, u_to, path=RULE_REG):
    """按 材料族（* 通用）+ 单位方向 找登记规则；族匹配优先于通用。"""
    rules = load_rules(path)
    hit_general = None
    for r in rules:
        if (IP.unit_norm(r.get("源单位")) == IP.unit_norm(u_from)
                and IP.unit_norm(r.get("目标单位")) == IP.unit_norm(u_to)):
            fam = str(r.get("材料族") or "")
            if fam == "*":
                hit_general = hit_general or r
            elif fam and fam in str(name):
                return r
    return hit_general


def specnorm(s):
    """规格比对归一：去空白/全角，统一 φ～Φ 与短横。"""
    t = IP.norm(s)
    for ch in ("～", "~", "—", "－", "-"):
        t = t.replace(ch, "")
    return t.replace("Φ", "Φ").upper()


RE_DIGITS = re.compile(r"[0-9０-９.．×xX*φΦΦΦ~～\-—/]+")


def bare_name(s):
    """名称主体：去掉规格数字与符号，只留品名（镀锌铁丝 φ1.2 → 镀锌铁丝）。"""
    return RE_DIGITS.sub("", IP.norm(s))


RE_TIER = re.compile(r"(\d+(?:\.\d+)?\s*KN|C\d{2,3}|Φ\s*\d+(?:[-~]\d+)?)", re.I)


def tiers(s):
    """规格档位标识：8KN/10KN、C30/C35、Φ12-18 这类。Φ 区间同时登记端点。"""
    out = set()
    txt = str(s or "")
    for t in RE_TIER.findall(txt):
        t = t.replace(" ", "").upper()
        out.add(t)
        if t.startswith("Φ"):
            for n in re.findall(r"\d+", t):
                out.add("Φ" + n)
    return out


def spec_ok(a, b):
    """规格档一致：完全相同 / 包含 / 对方为「综合」档。"""
    x, y = specnorm(a), specnorm(b)
    if not x or not y:
        return bool(x) == bool(y) or not x or not y
    if x == y or x in y or y in x:
        return True
    return y in SPEC_TIER_VALUES or x in SPEC_TIER_VALUES


def is_non_material(name, unit):
    if str(unit or "").strip() in NONMAT_UNITS:
        return True
    n = str(name or "")
    return any(k in n for k in NONMAT_KEYS)


def is_asphalt_raw(name):
    n = str(name or "")
    return "沥青" in n and "沥青混凝土" not in n


def diagnose(ip, period, name, spec, unit, city=None, scopes=None):
    """返回 {原因, nearest, nearest_spec, nearest_unit, 差异点, 换算系数, 换算后价(含税/目标单位)}。"""
    out = {"原因": None, "nearest": None, "nearest_spec": None, "nearest_unit": None,
           "差异点": None, "换算系数": None, "换算后价": None, "候选": None}
    if is_non_material(name, unit):
        out["原因"] = R_NONMAT
        out["差异点"] = "以「%s」计量的定额综合项，不与实体材料匹配" % (unit or "?")
        return out
    if is_asphalt_raw(name):
        out["原因"] = R_ASPHALT
        out["差异点"] = "名称含沥青（原材料），match_suspect=1，清标前不用"
        return out
    cands = ip.candidates(period, name, city=city, limit=5000, min_lcs=0.0)
    if scopes:
        keep = {"CITY": "CITY_%s" % city, "COUNTY": "COUNTY_", "PROVINCE": "PROVINCE_全省"}
        allow = [keep[k] for k in scopes if k in keep]
        cands = [c for c in cands
                 if any(str(c.get("price_scope") or "").startswith(a) for a in allow)]
    # 用「名称+规格」合成串重算相似度（池内行常把规格并进 name、spec 留空）
    key = "%s %s" % (name or "", spec or "")
    for c in cands:
        c["lcs"] = IP.lcs_ratio(key, "%s %s" % (c.get("name") or "", c.get("spec") or ""))
    cands = [c for c in cands if c["lcs"] >= 0.20]
    cands.sort(key=lambda x: (-x["lcs"], 0 if str(x["price_scope"]).startswith("CITY_") else 1))
    cands = cands[:10]
    if not cands:
        out["原因"] = R_NO_ITEM
        out["差异点"] = "同期（%s）范围内无任何候选" % period
        return out
    out["候选"] = [{k: c.get(k) for k in ("name", "spec", "unit", "price", "tax",
                                          "price_scope", "issue", "page", "lcs")} for c in cands[:3]]
    nearest = cands[0]
    out.update({"nearest": nearest.get("name"), "nearest_spec": nearest.get("spec"),
                "nearest_unit": nearest.get("unit"),
                "scope_used": nearest.get("price_scope")})
    # ① 品目闸门：名称 LCS ≥0.60 才算同一品目（沥青的教训：品目错，单位换算只会放大偏差）
    same_item = [c for c in cands if c["lcs"] >= LCS_SAME_ITEM
                 or IP.lcs_ratio(bare_name(name), bare_name(c.get("name"))) >= 0.80]
    if not same_item:
        out["原因"] = R_DIFF_ITEM
        out["差异点"] = "最相近是「%s」（LCS %.2f），非同一品目" % (
            nearest.get("name"), nearest.get("lcs"))
        return out
    # ② 规格档
    def _cand_spec(c):
        return c.get("spec") or c.get("name") or ""

    ta = tiers(spec or name)
    # 档位闸门：两边都有档位标识且完全不交 → 规格档不符（8KN 的价绝不配 12.5KN 的用量）
    spec_ok_list = [c for c in same_item
                    if spec_ok(spec or name, _cand_spec(c))
                    and not (ta and tiers(_cand_spec(c)) and not (ta & tiers(_cand_spec(c))))]
    if not spec_ok_list:
        out["原因"] = R_SPEC
        out["差异点"] = "品目同一但规格档不符：本项「%s」vs 信息价「%s」" % (
            spec or "空", nearest.get("spec") or "空")
        return out
    # ③ 单位
    for c in spec_ok_list:
        f = IP.unit_factor(c.get("unit"), unit)   # 信息价单位 → 本项单位
        if f:
            out["原因"] = R_UNIT
            out["换算系数"] = f
            out["nearest"], out["nearest_spec"], out["nearest_unit"] = (
                c.get("name"), c.get("spec"), c.get("unit"))
            out["差异点"] = ("品目同一、规格档一致，仅单位不同：信息价「%s」→ 本项「%s」，"
                         "单价 ×%g（价格换算）" % (c.get("unit"), unit, f))
            out["_选中"] = c
            out["换算后价"] = round(float(c["price"]) * f, 6)
            return out
    # ④ 单位不可直接换：先要求「同期同规格唯一价」，再查登记规则（需规格推导的必须登记）
    price_set = {str(c.get("price")) for c in spec_ok_list}
    if len(price_set) > 1:
        out["原因"] = R_UNIT_NO
        out["差异点"] = "品目同一、单位可换算，但同期同规格有 %d 条不同价（%s），需人工择价" % (
            len(price_set), "、".join(sorted(price_set)))
        return out
    for c in spec_ok_list:
        rule = find_rule(name, c.get("unit"), unit)
        if rule and rule.get("系数"):
            f = float(rule["系数"])
            out.update({"原因": R_UNIT_DERIVE, "换算系数": f,
                        "nearest": c.get("name"), "nearest_spec": c.get("spec"),
                        "nearest_unit": c.get("unit"), "_选中": c,
                        "换算后价": round(float(c["price"]) * f, 6),
                        "推导依据": rule.get("推导依据"),
                        "差异点": "品目同一、规格一致；单位 %s→%s 需**规格推导**，"
                               "已登记：%s" % (c.get("unit"), unit, rule.get("推导依据"))})
            return out
    out["原因"] = R_UNIT_NO
    out["差异点"] = "品目同一但单位 %s vs %s 不可换算（无登记推导依据：需密度/厚度/规格或另一口径报价）" % (
        spec_ok_list[0].get("unit"), unit)
    return out


def converted_price_ex_tax(diag, price_basis="ex_tax"):
    """把「换算后价」（含税、目标单位）按税率折成除税价。"""
    c = diag.get("_选中") or {}
    p = diag.get("换算后价")
    if p is None:
        return None, None
    if price_basis != "ex_tax":
        return p, "含税价（换算后）"
    r = IP.tax_rate(c.get("tax"))
    if r is None:
        return None, "无税率，无法除税"
    return round(p / (1.0 + r), 4), "除税 = 含税 %.4f ÷ (1+%d%%)" % (p, round(r * 100))
