# -*- coding: utf-8 -*-
"""清单异常规则（G3）：把「靠人眼看」的清单异常做成可机检的规则集。

规则来源：costing-master `input-specs/excel-boq.md` §异常判断规则（已核对原文），
按本组能不能在**现有真实件**上判，分成三类，绝不把「判不了」写成「通过」：

  ✅ 可机检（本期实现 A01–A04）
  ⚠  有条件（A07 需口径；口径未定 → 不执行，输出「未执行」而不是「通过」）
  ❌ 不适用（A05/A06 需定额量与清单量两列同表；A09 需变更/签证/结算多份文件）
  ⚠  疑似（A08/A10 只能标疑似，须人工与市场资料比）

纪律：全部输出「疑似」，不定性、不改价、不估算；判不了的一律写「不适用」并给原因。
"""
import re

try:
    import feature_check as fc
except ImportError:                      # pragma: no cover
    fc = None

try:
    import scope_check as sc
except ImportError:                      # pragma: no cover
    sc = None

try:
    import caliber_structural_check as cs
except ImportError:                      # pragma: no cover
    cs = None

# 单位与项目名称的显性不匹配（只放高置信组合，避免误报）
UNIT_MISMATCH = [
    (re.compile(r"钢筋|型钢|钢板|钢梁|铁件"), {"m3", "m²", "m2", "㎡"}, "钢构件按 t 计量，不应用面积/体积单位"),
    (re.compile(r"混凝土|砼"), {"t", "吨", "kg"}, "混凝土按体积 m³ 计量，不应用重量单位"),
    (re.compile(r"模板"), {"t", "吨", "m", "米"}, "模板按面积 m² 计量"),
    (re.compile(r"(电缆|电线|导线)(?!终端头|电缆头|接头)"), {"m2", "m²", "㎡", "m3", "个"},
     "电缆电线按长度 m 计量（终端头/接头按「个」不在此列）"),
    (re.compile(r"管道|管材|给水管|排水管"), {"kg", "t", "吨"}, "管道按长度 m 计量"),
    (re.compile(r"土方|回填|挖.*土|运土"), {"t", "吨", "m", "米"}, "土方按体积 m³ 计量"),
    (re.compile(r"路面|基层|垫层|面层"), {"t", "吨", "kg", "m", "米"}, "路面/基层按面积 m² 计量"),
]

# 按项目名称决定「必查字段」（照上游 19 专业必查字段表收敛到市政道路场景）。
# 只有名称命中某条规则、而该规则要求的关键字缺失时才报，不做全表泛检——
# 否则短特征（如「路基注浆加固」）会被一律判成"要素不全"，每本报满，等于没有信号。
REQ_BY_NAME = [
    (re.compile(r"沥青混凝土"), re.compile(r"(AC-\d+|SBS|改性|厚\s*\d+|\d+\s*(cm|mm))"),
     "沥青混凝土须写明型号（如 AC-13）或厚度"),
    (re.compile(r"(?<!沥青)混凝土|砼"), re.compile(r"(C\d{2}|MU\d+|强度等级|抗折|抗渗)"),
     "混凝土须写明强度等级（如 C35）"),
    (re.compile(r"钢筋"), re.compile(r"(Φ|φ|HRB|HPB|直径|\d+\s*mm|Φ\d+)"),
     "钢筋须写明牌号与直径（如 HRB400 Φ16）"),
    (re.compile(r"(路面|基层|垫层|面层|路床)"), re.compile(r"(厚\s*\d+|\d+\s*(cm|mm)|层厚)"),
     "路面/基层须写明厚度"),
    (re.compile(r"(侧石|平石|缘石|路缘石|护脚|树池)"), re.compile(r"(花岗岩|混凝土|大理石|规格|\d+\s*[×xX*]\s*\d+)"),
     "侧石/平石须写明材质或规格"),
    (re.compile(r"管"), re.compile(r"(DN\s*\d+|Φ\s*\d+|φ\s*\d+|d\s*\d+|管径)"),
     "管道须写明管径与材质"),
    (re.compile(r"(电缆|电线|导线)"), re.compile(r"(YJV|VV|BV|YJLV|KVV|BVR|RVV|mm2|mm²|截面)"),
     "电缆电线须写明型号与截面"),
]

CODE_RE = re.compile(r"^(\d{12}|\d{2}B\d{3})$")
UNIT_OK = {"m", "m2", "m²", "㎡", "m3", "m³", "t", "kg", "个", "只", "项", "套", "组", "座", "台", "处", "根", "块", "处", "m²", "kg", "株", "棵"}


def _norm_unit(u):
    s = str(u or "").strip().replace("㎡", "m²").replace("m2", "m²")
    s = s.replace("m3", "m³")
    return s


def a01_code(rows):
    """A01 编码：为空 / 位数异常 / 同单位工程内重复。"""
    empty, bad, dup = [], [], []
    seen = {}
    for x in rows:
        code = str(x.get("code") or "").strip()
        if not code:
            empty.append(x)
            continue
        if not CODE_RE.match(code):
            bad.append({"code": code, "name": x.get("name"), "len": len(code), "源": x.get("源")})
        seen.setdefault(code, []).append(x)
    for code, items in seen.items():
        if len(items) > 1:
            dup.append({"code": code, "count": len(items), "源": [i.get("源") for i in items][:4],
                        "name": items[0].get("name"),
                        "amounts": [str(i.get("amount")) for i in items]})
    return {"空编码": len(empty), "位数异常": bad, "重复编码": dup,
            "命中": bool(empty or bad or dup)}


def a02_feature(rows):
    """A02 项目特征：整体为空 + 必查字段完整率（G4 字段表）。

    不逐条往外喷「疑似」——13 本实测每本都有 8–25 项缺字段（审核书特征描述普遍不全），
    逐条报会把 C5 刷满、等于零信号。这里只给**完整率 + 缺项 TOP**，逐项明细留在 JSON。
    """
    empty = [x for x in rows if not str(x.get("feature") or "").strip()]
    if fc is None:
        # 字段模块缺失时退回只判「特征为空」，并明确标注未做完整率
        return {"特征为空": len(empty),
                "特征为空项": [{"code": x.get("code"), "name": x.get("name")} for x in empty[:10]],
                "缺必查字段数": None, "完整率": None, "按字段汇总": {},
                "明细": [], "命中": bool(empty),
                "说明": "feature_check 模块缺失，只判特征是否为空"}
    g = fc.check_rows(rows)
    classified = g["归类数"] or 0
    complete = classified - g["缺失项数"]
    rate = round(complete / classified * 100, 1) if classified else None
    return {"特征为空": len(empty),
            "特征为空项": [{"code": x.get("code"), "name": x.get("name")} for x in empty[:10]],
            "归类数": classified, "未归类数": g["未归类数"],
            "缺必查字段数": g["缺失项数"], "完整率": rate,
            "按字段汇总": g["按字段汇总"], "明细": g["明细"], "命中": bool(empty or g["缺失项数"])}


def a04_amount(rows, tol="0.01"):
    """A04 合价 ≠ 工程量×综合单价。

    必须用 Decimal 精确算：float 下 223.5×111.55 会得 24931.432499… 舍成 24931.42，
    与表内 24931.43 差 0.01，被误报成错价（boq_xlsx 早有同口径校验，这里是它的复核）。

    **换算行不算错价**（2026-11-11 补，来源：审查侧 40# 复算实测）：
    「换」行与「×系数」行的单价列显示的是**换算前基价**，合价按换算后计。
    40#建筑 72 行里有 36 行是这类，直接判 `合价≠量×单价` 会全部误报（差 9,414.35 由系数解释）。
    判据：`k = 合价 / (量×单价)`，若 k≠1 但 k 至多两位小数且落在合理系数区间，判「换算行」、单列统计、不判错。
    """
    from decimal import ROUND_HALF_UP, Decimal
    Q = Decimal("0.01")
    tol = Decimal(tol)
    bad, conv = [], []
    for x in rows:
        q, p, a = x.get("qty"), x.get("price"), x.get("amount")
        if q is None or p is None or a is None:
            continue
        calc = (Decimal(str(q)) * Decimal(str(p))).quantize(Q, rounding=ROUND_HALF_UP)
        diff = (Decimal(str(a)) - calc).quantize(Q)
        if abs(diff) <= tol:
            continue
        k = None
        if calc and calc != 0:
            k = (Decimal(str(a)) / calc).quantize(Decimal("0.0001"))
        is_conv = False
        if k is not None:
            k2 = k.quantize(Q)
            # 至多两位小数（典型系数 1.4 / 1.15 / 1.05），且在合理区间。
            # 注意必须与 k 本身比（k2 == k），否则任何数都会被四舍五入成"两位小数"而全部判成换算行。
            is_conv = (k2 == k) and (Decimal("0.05") <= k <= Decimal("20"))
        rec = {"code": x.get("code"), "name": x.get("name"),
               "qty": q, "price": p, "amount": a, "calc": str(calc), "diff": str(diff),
               "源": x.get("源")}
        if is_conv:
            rec["系数"] = str(k)
            rec["说明"] = "换算行：合价 = 量 ×（单价×系数），单价列为换算前基价"
            conv.append(rec)
        else:
            bad.append(rec)
    return {"命中数": len(bad), "明细": bad[:10], "命中": bool(bad),
            "换算行数": len(conv), "换算行": conv[:10]}


def a03_unit(rows):
    """A03 单位与项目名称明显不匹配（只判高置信组合）。"""
    hits = []
    for x in rows:
        name = str(x.get("name") or "")
        unit = _norm_unit(x.get("unit"))
        if not name or not unit:
            continue
        for rx, bad_units, why in UNIT_MISMATCH:
            if rx.search(name) and unit in bad_units:
                hits.append({"code": x.get("code"), "name": name, "unit": unit, "理由": why, "源": x.get("源")})
                break
    return {"命中数": len(hits), "明细": hits[:10], "命中": bool(hits)}


def a07_caliber(rows, summary_names, caliber=None, measure_names=None):
    """A07/S 新旧标准结构混用（委托 caliber_structural_check，G7）。

    2024 版规费并入人工费/管理费不再单列；措施费更名「安全生产措施费」。
    口径未定 → 不执行（写「未执行·缺口径」，绝不写「通过」）。
    """
    names = summary_names or []
    has_fee = any("规费" in str(n or "") for n in names)
    if cs is None:
        if caliber not in ("2013", "2024"):
            return {"执行": False, "原因": "口径未定（caliber=%r），本条不执行" % (caliber,),
                    "观察": "汇总表中存在「规费」行" if has_fee else "汇总表中无「规费」行"}
        return {"执行": True, "命中": False,
                "说明": "caliber_structural_check 模块缺失，仅比对规费（口径=%s，规费%s）" % (
                    caliber, "有" if has_fee else "无")}
    r = cs.check(names, measure_names, caliber)
    return {
        "执行": r["执行"],
        "原因": r.get("原因"),
        "命中": bool(r["命中"]),
        "说明": cs.flag_text(r),
        "观察": r.get("观察"),
        "不可机检": r.get("不可机检"),
        "实测状态": r.get("实测状态"),
        "明细": r["命中"],
    }


def not_applicable():
    """判不了的四条：写清原因，不冒充通过。"""
    return {
        "A05 清单量与定额量混列": "不适用·需定额工程量与清单工程量同表分列（表-08 只给清单量）",
        "A06 清单量与定额量差异大": "不适用·同上，缺定额量与计算规则说明",
        "A08 安全文明/增值税被下浮或并入综合单价": "未实现·需与措施费、税金单价比对，属疑似级",
        "A09 同一清单项重复计取": "不适用·需合同清单/变更/签证/结算多份文件对照，本期只有审核书",
        "A10 综合单价显著偏离市场": (
            "2021-06 冻结（2026-11-11）：基准=工程同期省信息价（level 1、期号+城市、默认除税），"
            "分市命中 25.6%<65%、±5% 内 24.3%<40% → 只出覆盖门槛、不出偏差，exit 2；"
            "三族可出「分族参考·非全量定标」，沥青族 match_suspect=1 不用。"
            "2023-01 起已执行。实现 tools\\real\\a10_price_deviation.py"),
    }


def a11_scope(rows):
    """A11 疑似漏项（父子伴随法）：有某工序却完全没有其必然伴随的项。

    只判「整个构件类缺失」；没有图纸/招标范围不得认定完整漏项，一律标疑似+需人工确认。
    同类工程基线法需要整批数据，在 audit_check 批量跑完时统一做，不在单本里判。
    """
    if sc is None:
        return {"执行": False, "原因": "scope_check 模块缺失"}
    a = sc.analyze(rows)
    return {"执行": True, "命中数": len(a["父子伴随"]),
            "构件类": sorted(sc.categories_of(rows)),
            "明细": a["父子伴随"], "命中": bool(a["父子伴随"])}


def analyze(rows, summary_names=None, caliber=None, measure_names=None):
    a1 = a01_code(rows)
    a2 = a02_feature(rows)
    a3 = a03_unit(rows)
    a4 = a04_amount(rows)
    a7 = a07_caliber(rows, summary_names or [], caliber, measure_names)
    a11 = a11_scope(rows)
    flags = []
    if a1["空编码"]:
        flags.append("A01 编码为空 %d 项" % a1["空编码"])
    if a1["位数异常"]:
        flags.append("A01 编码位数异常 %d 项：%s" % (
            len(a1["位数异常"]), "、".join(x["code"] for x in a1["位数异常"][:5])))
    if a1["重复编码"]:
        flags.append("A01 同一单位工程内重复编码 %d 组：%s" % (
            len(a1["重复编码"]), "、".join("%s×%d" % (x["code"], x["count"]) for x in a1["重复编码"][:5])))
    if a2["特征为空"]:
        flags.append("A02 项目特征为空 %d 项" % a2["特征为空"])
    if a2["缺必查字段数"]:
        top = sorted((a2["按字段汇总"] or {}).items(), key=lambda kv: -kv[1]["次数"])[:3]
        flags.append("A02 特征完整率 %s%%（%d/%d 项缺必查字段），缺项 TOP：%s"
                     % (a2["完整率"], a2["缺必查字段数"], a2["归类数"],
                        "、".join("%s×%d" % (k, v["次数"]) for k, v in top)))
    if a3["命中数"]:
        flags.append("A03 单位与名称不匹配 %d 项：%s" % (
            a3["命中数"], "；".join("%s %s(%s)" % (h["code"], h["name"], h["unit"]) for h in a3["明细"][:3])))
    if a4["命中数"]:
        flags.append("A04 合价≠量×单价 %d 项" % a4["命中数"])
    if a7.get("命中"):
        flags.append("A07 %s" % a7["说明"])
    if a11.get("执行") and a11.get("命中"):
        for h in a11["明细"]:
            flags.append("A11 疑似漏项·%s：%s（%s）" % (h["父项"], h["说明"], h["可能已含于"]))
    return {"A01_编码": a1, "A02_特征": a2, "A03_单位": a3, "A04_合价": a4, "A07_口径": a7,
            "A11_漏项": a11,
            "未覆盖规则": not_applicable(), "疑似": flags,
            "note": "全部为『疑似』，不构成定性；未覆盖的规则已写明原因，不视为通过。"}
