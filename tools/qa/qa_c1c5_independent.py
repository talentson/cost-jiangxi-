# -*- coding: utf-8 -*-
"""C1—C5 五项机检的**独立复核**（计价测试；不 import audit_check / feature_check / price_stats / anomaly_rules / template_adapter）。

做法：openpyxl 直读 26 份源 xlsx（13 本审核书版 + 13 本结算审核版），自己算 C1—C5，
再与 `out\\audit_check\\check_20261110_160251\\_summary.json` 逐本逐字段比对，对不上就列差。

口径（本脚本自己写死，写清才可比）
--------------------------------
C1 缺源：表-04/【费1】必须存在 一/二/三/四/五/六/七 七行；表-11（t04）顶层项可读；表-13（t04）规费/税金可读。
C2 混口径：税基 = 一+二+三+四+五；税率取表-13「税金」费率（fei1 取【费1】税金计算式里的 %）；
          表列总造价 = 七；按口径应交 = 税基×(1+税率)×0.945（0.945 由 13 本算术闭合反推，登记依据仍待核实）；
          差额 = 表列总造价 − 应交。
C3 取费依据：不可复算 = 「措施顶层项无计算基础且无费率」金额 + 「规费子项无费率」金额。
          t04 取 表-11/表-13；fei1 取 【费1】三（总价措施合计，审定）与 5.x 无 % 的项。
C4 量价：t04 取表-08 分部分项段有合价的行，fei1 取【分部1】送审合价行；
          前20%项占比 = Σ(最大的 ceil(0.2n) 项) / 合计；最大单项占比 = max/合计。
C5 清单异常：按 G4 市政构件表（14 类，名称优先/特征兜底）归类，hay = 名称 + " " + 特征；
          完整率 = 1 − 缺必查字段项数 / 归类数。fei1 另跑「特征从 C 列拆出」的第二口径（口径 B）。

用法：python tools\\qa\\qa_c1c5_independent.py
"""

import json
import math
import os
import re
import sys
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.abspath(os.path.join(HERE, "..", ".."))
SUMMARY = os.path.join(WS, "out", "audit_check", "check_20261110_160251", "_summary.json")
OUTROOT = os.path.join(WS, "out", "qa")
Z = Decimal("0")


def d2(x):
    if x is None:
        return None
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return Decimal(str(v))
    s = str(v).strip().replace(",", "")
    if not s or s in ("-", "—", "－"):
        return None
    try:
        return Decimal(s)
    except Exception:
        return None


def eq(a, b, tol="0.005"):
    if a is None or b is None:
        return a is None and b is None
    return abs(Decimal(str(a)) - Decimal(str(b))) <= Decimal(tol)


def sheets(path):
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    d = {n: [list(r) for r in wb[n].iter_rows(values_only=True)] for n in wb.sheetnames}
    wb.close()
    return d


def col_of(rows, h, kw, occ=0):
    hits = [i for i, v in enumerate(rows[h]) if kw in str(v or "")]
    return hits[occ] if len(hits) > occ else None


# --------------------------------------------------------------- G4 市政构件表（自写一份，语义同 00 §10.11）
def _f(name, rx, required=True):
    return {"字段": name, "rx": re.compile(rx), "required": required}


RULES = [
    ("钢筋", r"钢筋|型钢|铁件|预埋件",
     [_f("牌号", r"(HRB\s*\d+|HPB\s*\d+|HRB|HPB|螺纹|圆钢|带肋)"),
      _f("直径/规格", r"(Φ\s*\d+|φ\s*\d+|直径\s*\d+|Φ\d+|\d+\s*mm)"),
      _f("连接方式", r"(绑扎|焊接|机械连接|直螺纹|套筒)", False)]),
    ("拆除", r"(拆除|凿除|铣刨|破碎|挖除)",
     [_f("结构层厚度/材质", r"(厚\s*\d+|\d+\s*(cm|mm)|砼|混凝土|沥青|碎石|基层|面层|侧石|管道|井)", False),
      _f("运距", r"(运距|运输距离|\d+\s*(km|公里))"),
      _f("弃土/去向", r"(弃土|外运|回填|场内|不装车|堆放)", False)]),
    ("侧石/平石", r"(侧[（(]?平[、,，]?缘?[）)]?石|侧石|平石|缘石|路缘石|树池|护脚|靠背)",
     [_f("材质", r"(花岗岩|大理石|混凝土|预制|砖)"),
      _f("规格", r"(\d+\s*[×xX*]\s*\d+|规格)")]),
    ("铺装块料", r"(块料|铺砌|吸水砖|人行道板|铺装|彩砖|透水砖)",
     [_f("材质/规格", r"(吸水砖|彩砖|透水砖|花岗岩|混凝土|人行道板|规格|\d+\s*[×xX*]\s*\d+)"),
      _f("厚度/结合层", r"(厚\s*\d+|\d+\s*(cm|mm)|结合层|砂浆)")]),
    ("排水管道", r"(管道|钢管|波纹管|混凝土管|管材|排水管|给水管)",
     [_f("管材", r"(HDPE|PE|PVC|球墨|混凝土管|钢管|双壁波纹|塑料管|钢筋混凝土管|镀锌)"),
      _f("管径", r"(DN\s*\d+|Φ\s*\d+|φ\s*\d+|d\s*\d+|管径)"),
      _f("基础/接口", r"(基础|接口|砂垫层|混凝土基础|承插|热熔|粘接)", False),
      _f("埋深", r"(埋深|深度|\d+\s*m\s*深)", False)]),
    ("检查井/雨水口", r"(检查井|雨水口|井盖|井室|窨井|井筒)",
     [_f("材质/规格", r"(砖砌|混凝土|钢筋混凝土|球墨|铸铁|复合|Φ\s*\d+|\d+\s*[×xX*]\s*\d+|重型|轻型)"),
      _f("井深/尺寸", r"(深\s*\d+|\d+\s*m|尺寸|内径)", False)]),
    ("照明/交通", r"(灯杆|灯具|路灯|标志|标线|信号|电缆|电线|配管|终端头)",
     [_f("规格/型号", r"(LED|双臂|单臂|YJV|VV|BV|KVV|RVV|热熔|反光|Φ\s*\d+|\d+\s*m\s*高|\d+\s*W)"),
      _f("基础/管线", r"(基础|预埋|配管|套管|穿线)", False)]),
    ("模板", r"模板",
     [_f("部位", r"(垫层|基础|路面|梁|板|柱|墙|压顶|挡墙|井|盖板)"),
      _f("材质/支撑", r"(木模|钢模|组合钢|竹胶|支撑)", False)]),
    ("砌体/防水", r"(砖|砌体|砂浆|防水|卷材|涂膜|找平)",
     [_f("材料/强度", r"(MU\d+|M\d+|SBS|聚氨酯|水泥砂浆|强度等级|标号)"),
      _f("厚度/道数", r"(厚\s*\d+|\d+\s*(cm|mm)|道数|\d+\s*遍)", False)]),
    ("道路结构层", r"(路面|基层|垫层|面层|路床|水稳|碎石)",
     [_f("厚度", r"(厚\s*\d+|\d+\s*(cm|mm)|层厚|深\s*\d+)"),
      _f("材料类型", r"(沥青|水泥|碎石|水稳|混凝土|级配|SBS|改性|浆液)"),
      _f("压实度/强度", r"(压实度|K\s*\d|≥\s*\d+\s*%|水泥含量|\d+\s*%|MPa)", False)]),
    ("透层/粘层/封层", r"(透层|粘层|封层)",
     [_f("材料/型号", r"(PC-?\d|乳化沥青|改性沥青|SBS|沥青|规格)"),
      _f("用量", r"(用量|\d+(\.\d+)?\s*(kg/m|L/m|kg/㎡|L/㎡))", False)]),
    ("土工合成材料", r"(土工|加筋|抗裂贴|格栅|注浆|锚杆)",
     [_f("材料/规格", r"(抗裂贴|格栅|土工布|钢塑|镀锌|浆液|水泥浆|规格|\d+\s*(kN|g/m|mm))"),
      _f("深度/参数", r"(深\s*\d+|\d+\s*m|压力|MPa|注浆量)", False)]),
    ("混凝土", r"(?<!沥青)(混凝土|砼)",
     [_f("强度等级", r"(C\d{2}|MU\d+|强度等级|标号)"),
      _f("构件部位", r"(垫层|基础|路面|基层|面层|梁|板|柱|墙|护脚|压顶|靠背|井)"),
      _f("拌制方式", r"(商品砼|商品混凝土|现场搅拌|泵送|非泵送)", False),
      _f("抗渗/抗冻", r"(抗渗|P\d|F\d{2}|抗冻)", False)]),
    ("土方", r"(挖|回填|运土|土方|弃土|余方|清表)",
     [_f("土/石类别", r"(一|二|三|四)类土|土类别|土壤类别|土质|石类别|岩石|软石|次坚石|坚石"),
      _f("运距", r"(运距|运输距离|\d+\s*(km|公里))"),
      _f("弃土/回填去向", r"(弃土|回填|外运|场内|不装车|堆放)")]),
]
COMPILED = [(n, re.compile(rx), fs) for n, rx, fs in RULES]


def classify(name, feature):
    for n, rx, _ in COMPILED:
        if rx.search(name):
            return n
    hay = name + " " + (feature or "")[:60]
    for n, rx, _ in COMPILED:
        if rx.search(hay):
            return n
    return "未归类"


def check_rows(items):
    """items = [(code, name, feature)] → (项数, 归类数, 缺项数, 每项缺失明细, 按字段计数)"""
    n = len(items)
    cls, miss_items, by_field = 0, [], {}
    for code, name, feat in items:
        spec = classify(name, feat)
        if spec == "未归类":
            continue
        cls += 1
        fields = next(fs for nm, _, fs in COMPILED if nm == spec)
        hay = name + " " + (feat or "")
        miss = [f["字段"] for f in fields if f["required"] and not f["rx"].search(hay)]
        if miss:
            miss_items.append({"code": code, "专业": spec, "缺失": miss})
            for m in miss:
                by_field[m] = by_field.get(m, 0) + 1
    return n, cls, len(miss_items), miss_items, by_field


# --------------------------------------------------------------- 各模板解析
def parse_t04(path):
    sh = sheets(path)
    nm = list(sh.keys())

    def get(pre):
        k = next((x for x in nm if x.replace(" ", "").startswith(pre)), None)
        return sh[k] if k else []

    r04 = get("表-04")
    h = next((i for i, r in enumerate(r04) if any("汇总内容" in str(v or "") for v in r)), 0)
    ac = col_of(r04, h, "金额") or 4
    rows04, block = [], "pre"
    for r in r04[h + 1:]:
        seq, lab = str(r[0] or "").strip(), str(r[1] or "").strip()
        amt = num(r[ac]) if len(r) > ac else None
        if not seq and not lab:
            continue
        if seq == "五":
            block = "gf"
        rows04.append({"seq": seq, "label": lab, "amount": amt, "block": block})

    def g(seq):
        for r in rows04:
            if r["seq"] == seq:
                return r["amount"]
        return None

    r11 = get("表-11")
    h11 = next((i for i, r in enumerate(r11) if any("序号" in str(v or "") for v in r)), 0)
    sc = col_of(r11, h11, "项目编码") or 0
    nc, bc, rc, ac11 = (col_of(r11, h11, "项目名称"), col_of(r11, h11, "计算基础"),
                        col_of(r11, h11, "费率"), col_of(r11, h11, "金额"))
    m_items = []
    for r in r11[h11 + 1:]:
        seq = str(r[sc] or "").strip()
        if not re.fullmatch(r"\d+(\.\d+)*", seq):
            continue
        m_items.append({"seq": seq,
                        "name": str(r[nc] or "").strip() if nc is not None else "",
                        "base": num(r[bc]) if bc is not None else None,
                        "rate": num(r[rc]) if rc is not None else None,
                        "amount": num(r[ac11]) if ac11 is not None else None})
    r13 = get("表-13")
    h13 = next((i for i, r in enumerate(r13) if any("序号" in str(v or "") for v in r)), 0)
    nc13, rc13, ac13 = col_of(r13, h13, "项目名称"), col_of(r13, h13, "费率"), col_of(r13, h13, "金额")
    f_items, tax_rate, tax_amt = [], None, None
    for r in r13[h13 + 1:]:
        seq = str(r[0] or "").strip()
        if not re.fullmatch(r"\d+(\.\d+)*", seq):
            continue
        it = {"seq": seq, "name": str(r[nc13] or "").strip() if nc13 is not None else "",
              "rate": num(r[rc13]) if rc13 is not None else None,
              "amount": num(r[ac13]) if ac13 is not None else None}
        f_items.append(it)
        if "税金" in it["name"]:
            tax_rate, tax_amt = it["rate"], it["amount"]
    r08 = get("表-08")
    h08 = next((i for i, r in enumerate(r08) if any("项目编码" in str(v or "") for v in r)), 0)
    cc, nc8 = col_of(r08, h08, "项目编码"), col_of(r08, h08, "项目名称")
    fc = col_of(r08, h08, "特征")
    qc, pc = col_of(r08, h08, "工程量"), col_of(r08, h08, "综合单价")
    ac8 = col_of(r08, h08, "综合合价") or col_of(r08, h08 + 1, "综合合价")
    items, in_meas = [], False
    for r in r08[h08 + 1:]:
        seq = str(r[0] or "").strip()
        code = re.sub(r"\s+", "", str(r[cc] or "")) if cc is not None else ""
        name = str(r[nc8] or "").strip() if nc8 is not None else ""
        amt = num(r[ac8]) if ac8 is not None else None
        if code and (code[0].isdigit() or "B" in code):
            items.append({"code": code, "name": name,
                          "feature": str(r[fc] or "").strip() if fc is not None else "",
                          "qty": num(r[qc]) if qc is not None else None,
                          "price": num(r[pc]) if pc is not None else None,
                          "amount": amt, "kind": "measure" if in_meas else "boq"})
        elif name and amt is not None and "措施" in name:
            in_meas = True
    return {"t04": {"one": g("一"), "two": g("二"), "three": g("三"), "four": g("四"),
                    "five": g("五"), "six": g("六"), "seven": g("七"),
                    "has": {k: any(x["seq"] == k for x in rows04)
                            for k in ("一", "二", "三", "四", "五", "六", "七")}},
            "m_items": m_items, "f_items": f_items, "tax_rate": tax_rate, "tax_amt": tax_amt,
            "items": [i for i in items if i["kind"] == "boq"]}


def parse_fei1(path):
    sh = sheets(path)
    nm = list(sh.keys())
    r1 = next((sh[k] for k in nm if k.startswith("【费1】")), [])
    rows = []
    for r in r1:
        seq, lab = str(r[0] or "").strip(), str(r[1] or "").strip()
        if not lab or lab.startswith("编制人") or lab.startswith("单位工程审核"):
            continue
        rows.append({"seq": seq, "label": lab,
                     "submit": num(r[4]) if len(r) > 4 else None,
                     "audit": num(r[7]) if len(r) > 7 else None,
                     "expr": str(r[2] or "") + str(r[5] or "")})
    r2 = next((sh[k] for k in nm if k.startswith("【分部1】")), [])
    h = next((i for i, r in enumerate(r2) if any("综合合价" in str(v or "") for v in r)), 0)
    a_cols = [i for i, v in enumerate(r2[h]) if "综合合价" in str(v or "")] if r2 else []
    q_cols = [i for i, v in enumerate(r2[h]) if "工程量" in str(v or "")] if r2 else []
    p_cols = [i for i, v in enumerate(r2[h]) if "综合单价" in str(v or "")] if r2 else []
    items = []
    in_meas = False
    for r in r2[h + 1:]:
        code = re.sub(r"\s+", "", str(r[1] or "")) if len(r) > 1 else ""
        cell = str(r[2] or "")
        parts = [p for p in cell.split("\n")]
        name = parts[0].strip()
        feat = "\n".join(parts[1:]).strip()
        if not code:
            if "措施" in cell:            # 部分审核书【分部1】并入单价措施段
                in_meas = True
            continue
        if not (code[0].isdigit() or "B" in code):
            continue
        items.append({"code": code, "name": name, "feature": feat,
                      "full": cell.replace("\n", " "),
                      "kind": "measure" if in_meas else "boq",
                      "qty1": num(r[q_cols[0]]) if len(q_cols) else None,
                      "price1": num(r[p_cols[0]]) if len(p_cols) else None,
                      "amt1": num(r[a_cols[0]]) if len(a_cols) else None,
                      "qty2": num(r[q_cols[1]]) if len(q_cols) > 1 else None,
                      "price2": num(r[p_cols[1]]) if len(p_cols) > 1 else None,
                      "amt2": num(r[a_cols[1]]) if len(a_cols) > 1 else None})
    return {"rows": rows, "items": items}


def pick(rows, seq, field):
    for r in rows:
        if r["seq"] == seq:
            return r[field]
    return None


# --------------------------------------------------------------- C1—C5
def calc_t04(pp):
    t, mi, fi, items = pp["t04"], pp["m_items"], pp["f_items"], pp["items"]
    # C1
    c1_missing = [k for k, v in t["has"].items() if not v]
    c1 = {"通过": not c1_missing, "缺失行": c1_missing, "表11可读": bool(mi), "表13可读": bool(fi)}
    # C2
    base = sum(x for x in (t["one"], t["two"], t["three"], t["four"], t["five"]) if x is not None)
    rate = pp["tax_rate"] if pp["tax_rate"] is not None else Decimal("9")
    due = d2(base * (1 + rate / 100) * Decimal("0.945"))
    c2 = {"税基": base, "税率": rate, "表列总造价": t["seven"], "应交": due,
          "差额": d2((t["seven"] or Z) - (due or Z))}
    # C3
    m_un = sum((x["amount"] or Z) for x in mi
               if "." not in x["seq"] and x["base"] is None and x["rate"] is None)
    m_top = [x for x in mi if "." not in x["seq"]]
    f_un = sum((x["amount"] or Z) for x in fi
               if re.fullmatch(r"1(\.\d+)?", x["seq"]) and x["seq"] != "1" and x["rate"] is None)
    c3 = {"措施顶层项": len(m_top), "措施有基数或费率": sum(1 for x in m_top if x["base"] is not None or x["rate"] is not None),
          "规费子项": len([x for x in fi if re.fullmatch(r"1(\.\d+)?", x["seq"])]),
          "规费有费率": len([x for x in fi if re.fullmatch(r"1(\.\d+)?", x["seq"]) and x["rate"] is not None]),
          "措施不可复算": m_un, "规费不可复算": f_un, "不可复算金额": m_un + f_un}
    # C4
    amts = [(i["amount"], i) for i in items if i["amount"] is not None and i["amount"] > 0]
    tot = sum(a for a, _ in amts)
    n = len(amts)
    topn = max(1, math.ceil(n * 0.2))
    ranked = sorted(amts, key=lambda x: -x[0])
    top_sum = sum(a for a, _ in ranked[:topn])
    c4 = {"行数": n, "合计": tot, "TOPN": topn,
          "前20%项占比": float(top_sum / tot) if tot else None,
          "最大单项占比": float(ranked[0][0] / tot) if tot else None,
          "最大单项": ranked[0][1]["code"] if ranked else None}
    # C5
    n5, cls, miss, miss_items, by_field = check_rows([(i["code"], i["name"], i["feature"]) for i in items])
    c5 = {"行数": n5, "归类数": cls, "未归类": n5 - cls, "缺必查字段": miss,
          "完整率_pct": round(100.0 * (cls - miss) / cls, 1) if cls else None,
          "按字段": dict(sorted(by_field.items(), key=lambda kv: -kv[1]))}
    return {"C1": c1, "C2": c2, "C3": c3, "C4": c4, "C5": c5}


def calc_fei1(pp, feat_mode="empty"):
    rows, items = pp["rows"], [i for i in pp["items"] if i["kind"] == "boq"]
    sub = lambda k: pick(rows, k, "submit")
    aud = lambda k: pick(rows, k, "audit")
    c1_missing = [k for k in ("一", "二", "三", "四", "五", "六", "七")
                  if not any(r["seq"] == k for r in rows)]   # 行在即算有源（金额空＝合法 0）
    c1 = {"通过": not c1_missing, "缺失行": c1_missing, "表11可读": True, "表13可读": True}
    base = sum(x for x in (aud("一"), aud("二"), aud("三"), aud("四"), aud("五")) if x is not None)
    tx = next((r for r in rows if r["seq"] == "六"), None)
    m = re.search(r"\*\s*([\d.]+)\s*%", tx["expr"] if tx else "") or re.search(r"\*\s*([\d.]+)\s*%",
                                                                              pick(rows, "六", "expr") or "")
    rate = Decimal(m.group(1)) if m else Decimal("9")
    due = d2(base * (1 + rate / 100) * Decimal("0.945"))
    c2 = {"税基": base, "税率": rate, "表列总造价": aud("七"), "应交": due,
          "差额": d2((aud("七") or Z) - (due or Z))}
    # C3：措施（总价措施合计 审定）+ 规费中计算式无 % 的项
    m_un = aud("三") or Z
    f_un = Z
    for r in rows:
        if re.fullmatch(r"5\.\d", r["seq"] or "") and r["audit"] is not None and "%" not in r["expr"]:
            f_un += r["audit"]
    c3 = {"措施顶层项": len([r for r in rows if r["seq"] in ("三",)]), "措施有基数或费率": 0,
          "规费子项": len([r for r in rows if re.fullmatch(r"5\.\d", r["seq"] or "")]),
          "规费有费率": len([r for r in rows if re.fullmatch(r"5\.\d", r["seq"] or "") and "%" in r["expr"]]),
          "措施不可复算": m_un, "规费不可复算": f_un, "不可复算金额": m_un + f_un}
    amts = [(i["amt1"], i) for i in items if i["amt1"] is not None and i["amt1"] > 0]
    tot = sum(a for a, _ in amts)
    n = len(amts)
    topn = max(1, math.ceil(n * 0.2))
    ranked = sorted(amts, key=lambda x: -x[0])
    c4 = {"行数": n, "合计": tot, "TOPN": topn,
          "前20%项占比": float(sum(a for a, _ in ranked[:topn]) / tot) if tot else None,
          "最大单项占比": float(ranked[0][0] / tot) if tot else None,
          "最大单项": ranked[0][1]["code"] if ranked else None}
    # 口径A（与摘要同口径）：整格当名称、特征视为空；口径B：首行当名称、其余当特征
    if feat_mode == "empty":
        feat_rows = [(i["code"], i["full"], "") for i in items]
    else:
        feat_rows = [(i["code"], i["name"], i["feature"]) for i in items]
    n5, cls, miss, miss_items, by_field = check_rows(feat_rows)
    c5 = {"行数": n5, "归类数": cls, "未归类": n5 - cls, "缺必查字段": miss,
          "完整率_pct": round(100.0 * (cls - miss) / cls, 1) if cls else None,
          "按字段": dict(sorted(by_field.items(), key=lambda kv: -kv[1])),
          "口径": "特征视为空（与摘要同口径）" if feat_mode == "empty" else "特征从 C 列拆出（口径B）"}
    return {"C1": c1, "C2": c2, "C3": c3, "C4": c4, "C5": c5}


# --------------------------------------------------------------- 比对
def main():
    summ = json.load(open(SUMMARY, encoding="utf-8"))
    # 源文件路径：审核书版 / 结算审核版
    settle_root = os.path.join(WS, "samples", "白改黑", "高新区航空小镇基础设施一期工程（结算审核）",
                               "白改黑道路及梧桐大道附属")
    audit_root = os.path.join(WS, "samples", "白改黑",
                              "1、高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核书）",
                              "高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程")
    comp, rows_out = [], []
    tot_c3 = {"fei1": Z, "t04": Z}
    for s in summ:
        tpl, fn = s.get("模板"), s.get("文件")
        if tpl not in ("fei1", "t04"):
            continue
        road = os.path.splitext(fn)[0]
        path = os.path.join((audit_root if tpl == "fei1" else settle_root), road, fn)
        if not os.path.exists(path):
            comp.append({"文件": fn, "模板": tpl, "状态": "源文件缺失", "path": path})
            continue
        mine = (calc_fei1(parse_fei1(path)) if tpl == "fei1" else calc_t04(parse_t04(path)))
        theirs = s["检查"]
        d = []
        # C1
        if mine["C1"]["通过"] != theirs["C1_缺源"]["通过"]:
            d.append("C1 通过=%s≠%s" % (mine["C1"]["通过"], theirs["C1_缺源"]["通过"]))
        # C2
        t2 = theirs["C2_混口径"]
        for k, mk in (("税基", "税基"), ("表列总造价", "表列总造价"), ("按口径应交", "应交")):
            if not eq(mine["C2"][mk], Decimal(str(t2[k]))):
                d.append("C2 %s 我%s≠他%s" % (k, mine["C2"][mk], t2[k]))
        if not eq(mine["C2"]["差额"], Decimal(str(t2["差额"]))):
            d.append("C2 差额 我%s≠他%s" % (mine["C2"]["差额"], t2["差额"]))
        # C3
        t3 = theirs["C3_取费依据"]
        if not eq(mine["C3"]["不可复算金额"], Decimal(str(t3["不可复算金额"]))):
            d.append("C3 不可复算 我%s≠他%s" % (mine["C3"]["不可复算金额"], t3["不可复算金额"]))
        tot_c3[tpl] += mine["C3"]["不可复算金额"]
        # C4
        t4 = theirs["C4_量价"]
        if int(t4["行数"]) != mine["C4"]["行数"]:
            d.append("C4 行数 我%d≠他%s" % (mine["C4"]["行数"], t4["行数"]))
        if not eq(mine["C4"]["合计"], Decimal(str(t4["合计"]))):
            d.append("C4 合计 我%s≠他%s" % (mine["C4"]["合计"], t4["合计"]))
        if abs((mine["C4"]["前20%项占比"] or 0) - float(t4["前20%项占比"])) > 0.0005:
            d.append("C4 前20%% 我%.4f≠他%.4f" % (mine["C4"]["前20%项占比"], t4["前20%项占比"]))
        if abs((mine["C4"]["最大单项占比"] or 0) - float(t4["最大单项占比"])) > 0.0005:
            d.append("C4 最大单项 我%.4f≠他%.4f" % (mine["C4"]["最大单项占比"], t4["最大单项占比"]))
        # C5
        t5 = theirs["C5_清单异常"]
        if int(t5["行数"]) != mine["C5"]["行数"]:
            d.append("C5 行数 我%d≠他%s" % (mine["C5"]["行数"], t5["行数"]))
        if int(t5["A02_缺必查字段"]) != mine["C5"]["缺必查字段"]:
            d.append("C5 缺必查 我%d≠他%s" % (mine["C5"]["缺必查字段"], t5["A02_缺必查字段"]))
        if t5.get("A02_特征完整率_pct") is not None and mine["C5"]["完整率_pct"] is not None:
            if abs(float(t5["A02_特征完整率_pct"]) - mine["C5"]["完整率_pct"]) > 0.05:
                d.append("C5 完整率 我%s≠他%s" % (mine["C5"]["完整率_pct"], t5["A02_特征完整率_pct"]))
        comp.append({"文件": fn, "模板": tpl, "road": road, "差异": d,
                     "mine": {k: {kk: str(vv) if isinstance(vv, Decimal) else vv
                                  for kk, vv in v.items()} for k, v in mine.items()}})
        rows_out.append((road, tpl, mine, theirs, d))

    print("== C1—C5 独立复核 %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    bad = 0
    for road, tpl, mine, theirs, d in rows_out:
        st = "一致" if not d else "不一致"
        if d:
            bad += 1
        print("[%-4s] %-12s %-4s C2税基 %14s C3不可复算 %12s C4前20%% %6.2f%% C5完整率 %5s%%"
              % (st, road, tpl, mine["C2"]["税基"], mine["C3"]["不可复算金额"],
                 (mine["C4"]["前20%项占比"] or 0) * 100,
                 mine["C5"]["完整率_pct"]))
        for x in d:
            print("        · " + x)
    print("\nC3 合计（我算）：fei1 %s / t04 %s" % (d2(tot_c3["fei1"]), d2(tot_c3["t04"])))
    print("C3 合计（摘要）：fei1 %s / t04 %s" % (
        d2(sum(Decimal(str(s["检查"]["C3_取费依据"]["不可复算金额"])) for s in summ if s.get("模板") == "fei1")),
        d2(sum(Decimal(str(s["检查"]["C3_取费依据"]["不可复算金额"])) for s in summ if s.get("模板") == "t04"))))

    # 合盛路 fei1 的口径 B（特征从 C 列拆出）
    p = os.path.join(audit_root, "合盛路", "合盛路.xlsx")
    if os.path.exists(p):
        b = calc_fei1(parse_fei1(p), feat_mode="split")
        print("\n合盛路 fei1 口径B（特征拆出）：归类 %d，缺必查 %d，完整率 %s%%（口径A %s%%）"
              % (b["C5"]["归类数"], b["C5"]["缺必查字段"], b["C5"]["完整率_pct"], None))

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    od = os.path.join(OUTROOT, "C1C5_" + stamp)
    os.makedirs(od, exist_ok=True)
    with open(os.path.join(od, "result.json"), "w", encoding="utf-8") as f:
        json.dump({"ts": stamp, "summary_ref": SUMMARY, "不一致本数": bad,
                   "C3合计_我算": {k: str(d2(v)) for k, v in tot_c3.items()},
                   "books": comp}, f, ensure_ascii=False, indent=1)
    print("落盘：%s" % os.path.join(od, "result.json"))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
