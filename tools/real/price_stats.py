# -*- coding: utf-8 -*-
"""量价交叉验证（G6）：单价离散度、大金额集中度、离群项。

为什么要有这个模块：我们此前所有结论都建立在**金额恒等式**上（合计=Σ明细、税金=税基×9%），
只能证明"数加得对"，不能发现"单价本身不对"。同类项单价离散、单项金额畸高、
大量散项——这三类都能纯机检发现，且不需要图纸。

纪律（照上游规则 + 本组硬规矩）：
  * 一律只出「疑似」，不定性、不改价、不估算；
  * 口径统一：占比分母 = **分部分项工程费合计**（不含措施、其他、规费、税金）；
  * 组内样本 < 3 不出 CV（样本不足会把正常特征差异误报成离群）；
  * 含量指标（kg/m² 等）在市政道路场景缺建筑面积，一律返回「不适用」，不硬套房建区间。

参考阈值来自 costing-master `references/boq-check-rules.md` 第八节（已核对原文）：
  8.1 同类项 CV = σ/μ，CV > 30% → 疑似套项错误或特征差异未在单价中体现
  8.3 TOP20 项合价占比 > 50% 且 < 85%；单项占比 > 20% → 重点核实；
      单项 < 0.01% 且项数 > 100 → 大量低价值散项
"""
from decimal import Decimal, InvalidOperation
from statistics import mean, pstdev

CV_LIMIT = 0.30
TOP20_MIN = 0.50
TOP20_MAX = 0.85
MAX_ITEM_LIMIT = 0.20
TINY_ITEM_RATIO = 0.0001
TINY_ITEM_COUNT = 100
MIN_GROUP_FOR_CV = 3
MIN_GROUP_FOR_IQR = 5
IQR_K = 1.5


def _d(v):
    if v is None:
        return None
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


def _f(x):
    return float(x) if x is not None else None


def _group_key(item):
    """同类项分组键：同名称 + 同单位。

    不把「特征」放进键里——恰恰是要看同一名称下单价是否被特征差异撑开了离散度；
    特征原文会随组一起输出，供人工判断"是特征差异还是套项错误"。
    """
    return (str(item.get("name") or "").strip(), str(item.get("unit") or "").strip())


def concentration(rows, total):
    """大金额集中度（口径：分母=分部分项工程费合计）。

    阈值来自上游 8.3「TOP 20 项占比 50%~85%」，但那条是按**大型房建清单**（数百项）写的。
    市政道路单本只有 24–56 项，绝对 TOP20 已覆盖全表（实测 13 本全部 >91%），
    照搬会把每一本都报成「过度集中」——等于没有信号。
    因此：
      * 相对指标（主判据，n≥20 时启用）：前 20% 项（至少 3 项）金额占比，50%~85%；
      * 绝对指标（仅 n≥100 时启用）：TOP 20 项占比，50%~85%，与上游原意一致；
      * 单项占比 >20% 与「<0.01% 且项数>100」两条不随规模变化，始终启用。
    """
    res = {"top20_ratio": None, "top_n_ratio": None, "top_n": None,
           "max_item_ratio": None, "max_item": None,
           "tiny_item_count": 0, "top20": [], "flags": []}
    if not rows or not total or total <= 0:
        res["flags"].append("分部分项合计为空或为 0，集中度不计算")
        return res
    ordered = sorted(rows, key=lambda x: _d(x.get("amount")) or Decimal(0), reverse=True)
    n = len(ordered)
    top20 = ordered[:20]
    res["top20"] = [{"code": x.get("code"), "name": x.get("name"),
                     "amount": str(_d(x.get("amount")) or "0"),
                     "源": x.get("源"),
                     "ratio": round(float((_d(x.get("amount")) or Decimal(0)) / total), 6)}
                    for x in top20[:10]]
    res["top20_ratio"] = round(float(sum((_d(x.get("amount")) or Decimal(0)) for x in top20) / total), 4)

    n_top = max(3, -(-n // 5))          # ceil(n*20%)
    res["top_n"] = n_top
    res["top_n_ratio"] = round(float(sum((_d(x.get("amount")) or Decimal(0)) for x in ordered[:n_top]) / total), 4)

    mx = ordered[0]
    res["max_item"] = {"code": mx.get("code"), "name": mx.get("name"),
                       "amount": str(_d(mx.get("amount")) or "0")}
    res["max_item_ratio"] = round(float((_d(mx.get("amount")) or Decimal(0)) / total), 4)
    tiny = [x for x in rows if ((_d(x.get("amount")) or Decimal(0)) / total) < Decimal(str(TINY_ITEM_RATIO))]
    res["tiny_item_count"] = len(tiny)

    if n >= 20:
        r = res["top_n_ratio"]
        if r < TOP20_MIN:
            res["flags"].append("前 %d%% 项（%d 项）占比 %.2f%% < 50%%：金额分散，需确认是否大量散项或工程量被拆碎"
                                % (20, n_top, r * 100))
        if r > TOP20_MAX:
            res["flags"].append("前 %d%% 项（%d 项）占比 %.2f%% > 85%%：金额过度集中，少数项决定总价，须重点核实"
                                % (20, n_top, r * 100))
    if n >= 100:
        r20 = res["top20_ratio"]
        if r20 < TOP20_MIN or r20 > TOP20_MAX:
            res["flags"].append("TOP20 项占比 %.2f%% 超出 50%%~85%%（n=%d，绝对口径）" % (r20 * 100, n))
    if res["max_item_ratio"] > MAX_ITEM_LIMIT:
        res["flags"].append("单项占比 %.2f%% > 20%%（%s %s）：重点核实工程量与单价"
                            % (res["max_item_ratio"] * 100, mx.get("code"), mx.get("name")))
    if res["tiny_item_count"] > TINY_ITEM_COUNT:
        res["flags"].append("单项占比 <0.01%% 的项共 %d 项 > 100：大量低价值散项" % res["tiny_item_count"])
    return res


def cv_groups(rows):
    """同类项单价离散度 CV = σ/μ（组内样本 ≥3 才算）。"""
    groups = {}
    for x in rows:
        p = _d(x.get("price"))
        if p is None or p <= 0:
            continue
        groups.setdefault(_group_key(x), []).append(x)
    out = []
    for (name, unit), items in groups.items():
        if len(items) < MIN_GROUP_FOR_CV:
            continue
        prices = [float(_d(x.get("price"))) for x in items]
        mu = mean(prices)
        if mu <= 0:
            continue
        sd = pstdev(prices)          # 总体标准差：这一组就是全部同类项，不是抽样
        cv = sd / mu
        rec = {"name": name, "unit": unit, "n": len(items),
               "mean": round(mu, 2), "std": round(sd, 2), "cv": round(cv, 4),
               "min": round(min(prices), 2), "max": round(max(prices), 2),
               "ratio_max_min": round(max(prices) / min(prices), 2) if min(prices) > 0 else None,
               "源": [x.get("源") for x in items][:8],
               "codes": [x.get("code") for x in items][:8],
               "features": [str(x.get("feature") or "")[:40] for x in items][:8],
               "flag": cv > CV_LIMIT}
        out.append(rec)
    out.sort(key=lambda x: -x["cv"])
    return out


def price_outliers(rows):
    """组内单价 IQR 离群（组内样本 ≥5）。"""
    groups = {}
    for x in rows:
        p = _d(x.get("price"))
        if p is None or p <= 0:
            continue
        groups.setdefault(_group_key(x), []).append(x)
    out = []
    for (name, unit), items in groups.items():
        if len(items) < MIN_GROUP_FOR_IQR:
            continue
        vals = sorted(float(_d(x.get("price"))) for x in items)
        n = len(vals)

        def q(p):
            pos = (n - 1) * p
            lo = int(pos)
            hi = min(lo + 1, n - 1)
            return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)

        q1, q3 = q(0.25), q(0.75)
        iqr = q3 - q1
        lo_b, hi_b = q1 - IQR_K * iqr, q3 + IQR_K * iqr
        for x in items:
            p = float(_d(x.get("price")))
            if p < lo_b or p > hi_b:
                out.append({"code": x.get("code"), "name": name, "unit": unit,
                            "源": x.get("源"),
                            "price": round(p, 2), "group_n": n,
                            "q1": round(q1, 2), "q3": round(q3, 2),
                            "bounds": [round(lo_b, 2), round(hi_b, 2)],
                            "feature": str(x.get("feature") or "")[:60]})
    return out


def quantity_sanity(rows):
    """工程量本身的显性异常：空值、负数、零、量级怀疑（不猜正确值）。"""
    res = {"null_qty": [], "negative_qty": [], "zero_qty": [], "null_price": []}
    for x in rows:
        q = _d(x.get("qty"))
        p = _d(x.get("price"))
        if q is None:
            res["null_qty"].append({"code": x.get("code"), "name": x.get("name")})
        elif q < 0:
            res["negative_qty"].append({"code": x.get("code"), "name": x.get("name"), "qty": str(q)})
        elif q == 0:
            res["zero_qty"].append({"code": x.get("code"), "name": x.get("name")})
        if p is None:
            res["null_price"].append({"code": x.get("code"), "name": x.get("name")})
    return res


def content_indices(rows, area_m2=None):
    """含量指标（钢筋 kg/m²、混凝土 m³/m²、模板 m²/m²）。

    缺建筑面积 → 一律「不适用」，绝不硬套房建区间；市政道路不适用本组区间。
    """
    if not area_m2:
        return {"applicable": False,
                "reason": "缺建筑面积，含量指标不适用（市政道路也不适用房建参考区间）"}
    return {"applicable": True, "area_m2": area_m2,
            "note": "本期不实现具体含量换算：需先确认工程量口径（是否含地下室、按 GB/T 50353）"}


def analyze(items, total=None, area_m2=None):
    """一站式量价检查。items 为 boq 明细（分部分项段，不含措施/规费/税金）。"""
    rows = [x for x in items if x.get("amount") is not None]
    if total is None:
        total = sum((_d(x.get("amount")) or Decimal(0)) for x in rows)
    total = _d(total) or Decimal(0)
    conc = concentration(rows, total)
    cvs = cv_groups(rows)
    outs = price_outliers(rows)
    sanity = quantity_sanity(rows)

    flags = list(conc["flags"])
    for g in cvs:
        if g["flag"]:
            r = g.get("ratio_max_min")
            src = "；".join([s for s in (g.get("源") or []) if s][:2])
            flags.append("同类项单价离散：%s（%s）n=%d，CV=%.1f%%，区间 %.2f–%.2f%s；"
                         "属『疑似』，须先看特征是否构成实质差异（层厚/材质/规格），再判是否套项错误%s"
                         % (g["name"], g["unit"], g["n"], g["cv"] * 100, g["min"], g["max"],
                            ("，最高/最低 %.2f 倍" % r) if r else "",
                            ("　源：%s" % src) if src else ""))
    for o in outs:
        flags.append("单价离群：%s %s 单价 %.2f 落在 [%.2f, %.2f] 之外（组内 n=%d）"
                     % (o["code"], o["name"], o["price"], o["bounds"][0], o["bounds"][1], o["group_n"]))
    # 同名清单单价差 ≥3 倍：这类最可能是「套错子目」而不是特征差异
    # 实测样本：合盛路 040204004001~004「安砌侧(平、缘）石」下挂一条「C15细石混凝土护脚」，
    # 单价 518.80 元/m，另三项花岗岩侧/平石 63.39~88.70 元/m，差 8.19 倍 —— 名称与特征不符
    for g in cvs:
        r = g.get("ratio_max_min")
        if g["flag"] and r and r >= 3:
            flags.append("同名清单单价差 %.2f 倍：%s（%s）；特征分别为「%s」——"
                         "若这些特征不构成实质价格差异，疑套错子目（须人工看特征，不自动定性）"
                         % (r, g["name"], g["unit"], "」「".join(g["features"][:4])))
    if sanity["null_qty"]:
        flags.append("工程量为空 %d 项（不得按 0 处理，需回源表补）" % len(sanity["null_qty"]))
    if sanity["negative_qty"]:
        flags.append("工程量为负 %d 项" % len(sanity["negative_qty"]))
    if sanity["zero_qty"]:
        flags.append("工程量为 0 %d 项" % len(sanity["zero_qty"]))
    if sanity["null_price"]:
        flags.append("综合单价为空 %d 项（不得按 0 处理）" % len(sanity["null_price"]))

    return {
        "rows": len(rows),
        "total": str(total),
        "concentration": conc,
        "cv_groups": cvs,
        "outliers": outs,
        "sanity": sanity,
        "content": content_indices(rows, area_m2),
        "flags": flags,
        "note": "全部结论均为『疑似』，不构成定性，不改价；含量指标缺建筑面积时不适用。",
    }
