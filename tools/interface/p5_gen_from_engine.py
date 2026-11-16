# -*- coding: utf-8 -*-
"""P5-C：引擎计算结果 → 江西电子标书 XML → lxml 离线 XSD 校验。

数据源：tools\\engine\\calc_boq_poc.py（10 条清单 / 2013 与 2024 两套口径）
口径↔XSD：2024 一般 → V4.0（清单规范 fixed 24规范）；2017 一般 → V3.5（清单规范 13规范）
结构由 XSD 模板生成（p5_gen_minimal.Gen），数值全部来自引擎；未组价的材料总汇保留占位并在报告标注。
产物：out\\jx_interface\\gen\\<tag>.xml + p5_engine_report.json
"""
import copy
import json
import os
import sys
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "engine"))

from lxml import etree  # noqa: E402

import calc_boq_poc as C  # noqa: E402
import p5_gen_minimal as base  # noqa: E402

ROOT = r"D:\dsh\计价软件"
XSDDIR = os.path.join(ROOT, "out", "jx_interface", "xsd")
OUTDIR = os.path.join(ROOT, "out", "jx_interface", "gen")

XSD_V40 = os.path.join(XSDDIR, "江西省清单计价文件交换标准V4.0__江西数据交换标准V4.0.xsd")
XSD_V35 = os.path.join(XSDDIR, "江西省清单计价文件交换标准V3.5__江西数据交换标准V3.5.xsd")


def D(x):
    return Decimal(str(x))


def m2(x):
    return str(D(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def q3(x):
    return str(D(x).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def set_attrs(el, **kw):
    for k, v in kw.items():
        if el is not None:
            el.set(k, "" if v is None else str(v))


def set_text(el, v):
    if el is not None:
        el.text = "" if v is None else str(v)


def kid(el, name):
    return el.find(name) if el is not None else None


def sub(parent, name, text=None, **attrs):
    e = etree.SubElement(parent, name)
    for k, v in attrs.items():
        e.set(k, str(v))
    if text is not None:
        e.text = str(text)
    return e


def fill_price(el, vals, text):
    """填 综合单价/综合合价：文本=金额，属性=组成。"""
    if el is None:
        return
    el.text = m2(text)
    for k, a in (("人工费", "人工费单价"), ("材料费", "材料费单价"),
                 ("机械费", "机械使用费单价"), ("管理费", "管理费单价"),
                 ("利润", "利润单价"), ("人工费调整", "人工费价差")):
        el.set(a, m2(vals.get(k, 0)))
    el.set("其中暂估价", "0")
    el.set("材料费价差", "0")
    el.set("机械费价差", "0")


def fill_sum_price(el, vals, text):
    """综合合价版本：属性名不同。"""
    if el is None:
        return
    el.text = m2(text)
    for k, a in (("人工费", "人工费合价"), ("材料费", "材料费合价"),
                 ("机械费", "机械使用费合价"), ("管理费", "管理费合价"),
                 ("利润", "利润合价"), ("人工费调整", "人工费价差")):
        el.set(a, m2(vals.get(k, 0)))
    el.set("其中暂估价", "0")
    el.set("材料费价差", "0")
    el.set("机械费价差", "0")


LIN = "建筑工程"


def build(xsd_path, tag, regime, combos_meta, summary=None):
    gen = base.Gen(xsd_path)
    root = gen.build()
    items, A, A1, A1_adj, A2, conv = C.build(regime)
    res = C.summarize(regime, A, A1, A1_adj, A2,
                      O=C.money(C.D(str(_summ.get("O", 0)))),
                      B=C.money(C.D(str(_summ.get("B", 0)))),
                      other=_summ.get("other") or [],
                      sources=_summ.get("sources") or {"其他项目": "无源", "单价措施": "无源",
                                                       "单价措施人工额": "无源"})
    r = C.R[regime]
    is2013 = tag.startswith("2017")

    # ---- 根属性 ----
    root.set("计价软件名称", "JX-Engine PoC 1.0")
    root.set("计价软件用户锁系列号", "JX-POC-LOCK-0001")
    root.set("报价方式", "清单")
    root.set("计税方式", "简易计税" if tag.endswith("简易") else "一般计税")
    root.set("发包方式", "总承包")
    if root.get("清单规范") is not None and root.get("规范版本", "").startswith("V3"):
        root.set("清单规范", "13规范")
    set_text(kid(root, "文件类型"), "招标")

    # ---- 工程描述 ----
    desc = kid(root, "工程描述")
    base_info = kid(desc, "基本信息")
    set_attrs(base_info, 项目编号="JX-POC-2026-001",
              项目名称="江西计价引擎 PoC（10 清单验收样例）",
              建筑面积="0", 总说明="引擎计算结果导出，仅用于交换格式闭环验证",
              标段名称="一标段")
    tender = None
    for name in ("工程招标信息", "工程投标信息", "工程标底信息"):
        tender = kid(desc, name)
        if tender is not None:
            break
    set_attrs(tender, 控制价=m2(res["total"]), 材料暂估价="0")
    # 清掉模板占位（示例文本），值必须可读
    for k, v in (("招标单位名称", "建设单位（PoC 样例）"),
                 ("招标单位法定代表人或其授权人", "（略）"),
                 ("工程结构", "框架结构"),
                 ("工程所在地", "市区"),
                 ("工程地点", "江西省"),
                 ("檐高", "0"),
                 ("层数", "0"),
                 ("编制人", "JX-Engine"),
                 ("审核人", "JX-Engine"),
                 ("复核人", "JX-Engine"),
                 ("编制单位", "JX-Engine PoC"),
                 ("编制单位法定代表人或其授权人", "（略）"),
                 ("编制时间", "2026-11-08"),
                 ("复核时间", "2026-11-08")):
        if tender.get(k) is not None:
            tender.set(k, v)

    # ---- 总工程 / 单项工程 / 单位工程 ----
    # V4.0 结构（XSD L673/L724）：措施/其他/费用汇总在「总工程」级；单位工程只含分部分项清单。
    # 所以单位工程@金额 按结构取分部分项合计（语义待真实 V4.0 导出件核实）。
    total_el = kid(root, "总工程")
    single = kid(total_el, "单项工程")
    set_attrs(single, 编码="01", 名称="单项工程一", 金额=m2(A))
    unit = kid(single, "单位工程")
    set_attrs(unit, 编码="0101", 名称="建筑工程（引擎验收样例）", 金额=m2(A),
              费用计算基数="直接费", 定额专业=LIN, 工程所在地="市区", 其中暂估价="0")

    # ---- 分部分项 ----
    fb = kid(unit, "分部分项工程量清单")
    set_attrs(fb, 金额=m2(A), 其中暂估价="0")
    tmpl = kid(fb, "清单子目")
    for ch in list(fb):
        fb.remove(ch)
    detail_stats = []
    item_detail = {}
    for it in items:
        qty = D(it["清单工程量"])
        e = copy.deepcopy(tmpl)
        fb.append(e)
        set_text(kid(e, "专业"), LIN)
        set_text(kid(e, "项目编码"), it["项目编码"])
        set_text(kid(e, "项目名称"), it["项目名称"])
        # 项目特征：来自 BOQ 特征（引擎样例里 features 在 BOQ，不在 items）
        feats = next((b["features"] for b in C.BOQ if b["code"] == it["项目编码"]), {})
        set_text(kid(e, "项目特征"), "；".join("%s:%s" % (k, v) for k, v in feats.items()))
        set_text(kid(e, "计量单位"), it["计量单位"])
        set_text(kid(e, "工程内容"), "")
        set_text(kid(e, "计算规则"), "")
        set_text(kid(e, "工程数量"), it["清单工程量"])
        set_text(kid(e, "措施项目"), "false")
        # 单方组成 = Σ(子目单方构成 × 含量)
        comp = {}
        for s in it["组价"]:
            cont = D(s["含量"])
            for k, v in s["构成"].items():
                comp[k] = comp.get(k, D(0)) + D(v) * cont
        fill_price(kid(e, "综合单价"), comp, it["综合单价"])
        fill_sum_price(kid(e, "综合合价"), comp, it["合价"])
        # 清单明细 → 定额子目
        det = kid(e, "清单明细")
        for ch in list(det):
            det.remove(ch)
        for s in it["组价"]:
            d = sub(det, "定额子目")
            sub(d, "专业", LIN)
            sub(d, "编码", s["子目"])
            sub(d, "名称", s["名称"])
            sub(d, "单位", s["定额单位"])
            sub(d, "数量", m2(s["子目工程量"]))
            sub(d, "计价基数", "0")
            sub(d, "费率", "0")
            fill_price(sub(d, "综合单价"), s["构成"], s["定额单位金额"])
            sv = {k: D(v) * D(s["子目工程量"]) for k, v in s["构成"].items()}
            fill_sum_price(sub(d, "综合合价"), sv, s["子目金额"])
            sub(d, "类型", "1")
            sub(d, "定额明细")
        item_detail[it["项目编码"]] = {"qty": it["清单工程量"],
                                       "unit_price": it["综合单价"],
                                       "amount": it["合价"]}
    detail_stats.append({"清单数": len(items), "分部分项合计": m2(A)})

    # ---- 措施项目清单 ----
    cs = kid(total_el, "措施项目清单")
    m_tmpl = kid(cs, "措施子目")
    for ch in list(cs):
        cs.remove(ch)
    measure_rows = []

    def add_measure(cat, code, name, base_val, rate, amount, ptype="费率组价"):
        e = copy.deepcopy(m_tmpl)
        cs.append(e)
        sub_el = kid(e, "专业")
        if sub_el is not None:
            set_text(sub_el, LIN)
        set_text(kid(e, "措施类别"), cat)
        set_text(kid(e, "项目编码"), code)
        set_text(kid(e, "项目类型"), ptype)
        set_text(kid(e, "项目名称"), name)
        set_text(kid(e, "项目特征描述"), "")
        set_text(kid(e, "工程内容"), "")
        set_text(kid(e, "计算规则"), "")
        set_text(kid(e, "计量单位"), "项")
        set_text(kid(e, "工程数量"), "1")
        set_text(kid(e, "计算基础"), m2(base_val))
        set_text(kid(e, "费率"), q3(rate))
        fill_price(kid(e, "综合单价"), {"人工费": 0}, amount)
        fill_sum_price(kid(e, "综合合价"), {"人工费": 0}, amount)
        for n in ("初始设立费用占比", "初始设立费用", "中期运行费用占比",
                  "中期运行费用", "后期拆除费用占比", "后期拆除费用"):
            set_text(kid(e, n), "0")
        measure_rows.append({"类别": cat, "名称": name, "金额": m2(amount)})

    _summ = summary or {}
    b1 = C.money(C.D(str(_summ.get("B1", 0))))     # 单价措施人工：无源=0，不再读常量
    if is2013:
        add_measure("其他", "CS-01", "单价措施费（2013 口径 B）", 0, 0, res["B"], "金额组价")
        add_measure("其他", "CS-02", "安全文明环保措施费（2013 口径合并项）",
                    D(A1) + b1, r["安全文明环保"],
                    C.money((A1 + b1) * D(r["安全文明环保"]) / 100))
        add_measure("临时设施费", "CS-03", "临时设施费",
                    D(A1) + b1, r["临时设施"],
                    C.money((A1 + b1) * D(r["临时设施"]) / 100))
        add_measure("其他", "CS-04", "其他总价措施费",
                    D(A1) + b1, r["其他总价措施"],
                    C.money((A1 + b1) * D(r["其他总价措施"]) / 100))
        measure_total = res["C"]
        safe_amount = D(0)
    else:
        add_measure("安全生产措施费", "CS-01", "安全生产措施费", A1, r["安全生产"], res["m1"])
        add_measure("文明施工费", "CS-02", "文明施工费", A1, r["文明施工"], res["m2"])
        add_measure("环境保护费", "CS-03", "环境保护费", A1, r["环境保护"], res["m3"])
        add_measure("临时设施费", "CS-04", "临时设施费", A1, r["临时设施"], res["m4"])
        measure_total = res["M"]
        safe_amount = res["m1"]

    # ---- 其他项目清单 ----
    other = kid(total_el, "其他项目清单")
    o_map = dict(res["other"])
    for node, key in (("暂列金额", "暂列金额"), ("专业工程暂估价", "专业工程暂估价"),
                      ("计日工", "计日工"), ("总承包服务费", "总承包服务费")):
        el = kid(other, node)
        if el is None:
            continue
        el.set("金额", m2(o_map.get(key, 0)))
    # 计日工：金额有、明细无 → 去掉 0 值明细行，用 @备注 声明（不得据明细复算）
    jrg = kid(other, "计日工")
    if jrg is not None:
        jrg.set("备注", "引擎未提供计日工明细：本节点无明细行，金额 %s 取引擎合计，"
                         "不得据明细复算（待补明细）" % m2(o_map.get("计日工", 0)))
        for row in list(jrg.iter("计日工子目")):
            row.getparent().remove(row)
    # 其他项目 800（招标代理费/合同约定的其他项目）→ V4.0 有专用节点
    other_800 = o_map.get("其他项目", 0)
    if D(other_800):
        qi = sub(other, "合同中约定的其他项目")
        sub(qi, "项目编码", "QT-01")
        sub(qi, "项目名称", "其他项目（招标代理费／合同约定的其他项目）")
        sub(qi, "单位", "项")
        sub(qi, "金额", m2(other_800))
        sub(qi, "备注", "引擎「其他项目（五类）」第 5 项；V4.0 落在本合同约定节点")

    # ---- 费用汇总 ----
    fee = kid(total_el, "费用汇总")
    h1 = kid(fee, "措施清单合计")
    set_text(kid(h1, "汇总内容"), "措施项目费合计")
    set_text(kid(h1, "金额"), m2(measure_total))
    set_text(kid(h1, "其中安全生产措施费"), m2(safe_amount))
    h2 = kid(fee, "其他清单合计")
    set_attrs(h2, 金额=m2(res["O"]))
    tax = kid(fee, "税金")
    if tax is None:
        tax = sub(fee, "税金")
    set_attrs(tax, 编码="SJ")
    if is2013:
        set_attrs(tax, 计算基础="分部分项工程费和措施项目费及其他项目费累加",
                  费率=q3(r["税金"]), 金额=m2(res["K"]))
    else:
        set_attrs(tax, 计算基础="分部分项工程费和措施项目费及其他项目费累加",
                  费率=q3(r["增值税"]), 金额=m2(res["V"]))
    if is2013 and D(res["I"]):
        gf = sub(fee, "其他费用子目")
        sub(gf, "费用编码", "GF")
        sub(gf, "汇总内容", "规费")
        sub(gf, "计算基础", "人工费和机械费")
        sub(gf, "费率", q3((D(r["社保"]) + D(r["公积金"]) + D(r["排污"]))))
        sub(gf, "金额", m2(res["I"]))
        sub(gf, "其中暂估价", "0")

    return root, {
        "tag": tag, "regime": regime, "xsd": xsd_path,
        "engine": {"A": m2(A), "B": m2(res.get("B", 0)) if is2013 else None,
                   "C": m2(measure_total), "O": m2(res["O"]),
                   "I": m2(res["I"]) if is2013 else None,
                   "K": m2(res["K"]) if is2013 else None,
                   "V": None if is2013 else m2(res["V"]),
                   "total": m2(res["total"])},
        "measure_rows": measure_rows,
        "items": item_detail,
    }


def summary_rows(root):
    """V4.0 语义（XSD 实读）：
    - 措施项目清单/其他项目清单/费用汇总 都在「总工程」级；单位工程只含分部分项清单；
    - 费用汇总定义（L1528）只有 措施清单合计/其他清单合计/税金/其他费用子目，**不含分部分项**；
    - 分部分项合计 = 分部分项工程量清单@金额（L~? 项目编码 fixed QDFHJ）；
    - 「分部分项清单合计定义」类型存在但**未被任何 element 引用**（死类型），V4.0 无总造价节点。
    → 因此：费用汇总自身 = 措施+其他+税金+规费；总造价只能是「分部分项@金额 + 费用汇总」的推导值，语义待真实 V4.0 导出件核实。
    """
    fb = root.find(".//分部分项工程量清单")
    fee = root.find(".//费用汇总")
    rows_fee = [
        ("措施清单合计", D(fee.find("措施清单合计").findtext("金额"))),
        ("其他清单合计", D(fee.find("其他清单合计").get("金额"))),
    ]
    tax = fee.find("税金")
    rows_fee.append(("税金", D(tax.get("金额")) if tax is not None else D(0)))
    gf = fee.find("其他费用子目")
    if gf is not None:      # 2024 口径无独立规费 → 该节点不存在，不计入「项数」
        rows_fee.append(("规费(其他费用子目)", D(gf.findtext("金额"))))
    fee_sum = sum((v for _, v in rows_fee), D(0))
    a = D(fb.get("金额"))
    units = [D(u.get("金额")) for u in root.findall(".//单位工程") if u.get("金额") is not None]
    unit_sum = sum(units, D(0))
    single = root.find(".//单项工程")
    ctrl = root.find(".//工程招标信息")
    s = single.get("金额") if single is not None else None
    c = ctrl.get("控制价") if ctrl is not None else None
    return {
        "分部分项@金额": m2(a),
        "费用汇总": [(n, m2(v)) for n, v in rows_fee],
        "费用汇总合计": m2(fee_sum),
        "Σ单位工程@金额": m2(unit_sum),
        "单项工程@金额": m2(s) if s is not None else None,
        "招标控制价": m2(c) if c is not None else None,
        "推导总造价(分部分项+费用汇总)": m2(a + fee_sum),
    }


def placeholder_audit(fp):
    txt = open(fp, encoding="utf-8").read()
    return {"示例文本": txt.count("示例文本"), "0000000000": txt.count("0000000000")}


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    scenarios = [
        ("2024一般", "2024", XSD_V40),
        ("2024简易", "2024j", XSD_V40),
    ]
    out = {"scenarios": []}
    all_ok = True
    for tag, regime, xsd in scenarios:
        try:
            root, meta = build(xsd, tag, regime, None)
        except Exception as e:
            out["scenarios"].append({"tag": tag, "error": "%s: %s" % (type(e).__name__, e)})
            all_ok = False
            continue
        fp = os.path.join(OUTDIR, "%s.xml" % tag)
        etree.ElementTree(root).write(fp, encoding="utf-8", xml_declaration=True, pretty_print=True)
        schema = etree.XMLSchema(etree.parse(xsd))
        ok = schema.validate(etree.parse(fp))
        errs = [{"line": e.line, "message": e.message} for e in schema.error_log][:10]
        sm = summary_rows(root)
        eng = meta["engine"]
        fee_rows = dict(sm["费用汇总"])
        # ★ V4.0 没有「总造价」节点：以下全是结构自洽检验 + 推导值，不叫金额闭环
        checks = {
            "分部分项@金额 − Σ单位工程@金额": m2(D(sm["分部分项@金额"]) - D(sm["Σ单位工程@金额"])),
            "Σ单位工程@金额 − 单项工程@金额": m2(D(sm["Σ单位工程@金额"]) - D(sm["单项工程@金额"])),
            "推导总造价 − 招标控制价": m2(D(sm["推导总造价(分部分项+费用汇总)"]) - D(sm["招标控制价"])),
            "推导总造价 − 引擎总造价": m2(D(sm["推导总造价(分部分项+费用汇总)"]) - D(eng["total"])),
            "措施清单合计 − 引擎措施合计": m2(D(fee_rows["措施清单合计"]) - D(eng["C"])),
        }
        # 其他项目清单明细相加 == 其他清单合计
        other = root.find(".//其他项目清单")
        o_sum = D(0)
        for n in ("暂列金额", "专业工程暂估价", "总承包服务费", "计日工"):
            el = other.find(n)
            if el is not None and el.get("金额") is not None:
                o_sum += D(el.get("金额"))
        for el in other.findall("合同中约定的其他项目"):
            o_sum += D(el.findtext("金额"))
        checks["其他项目明细相加 − 其他清单合计"] = m2(o_sum - D(eng["O"]))
        pa = placeholder_audit(fp)
        meta.update({"xml": fp, "xml_bytes": os.path.getsize(fp), "schema_valid": bool(ok),
                     "errors": errs, "summary": sm, "summary_checks": checks,
                     "placeholders": pa,
                     "金额闭环": "待核实（V4.0 无总造价/分部分项合计节点，只有推导式；需真实 V4.0 导出件确认单位工程@金额语义）"})
        all_ok = all_ok and bool(ok) and all(v == "0.00" for v in checks.values()) \
            and pa["示例文本"] == 0 and pa["0000000000"] == 0
        out["scenarios"].append(meta)
        print("%-8s schema=%s 元素=%d | 分部分项@金额=%s | 费用汇总(%d项)=%s | 推导总造价=%s" % (
            tag, "PASS" if ok else "FAIL", len(list(root.iter())), sm["分部分项@金额"],
            len(sm["费用汇总"]), sm["费用汇总合计"], sm["推导总造价(分部分项+费用汇总)"]))
        print("         结构自洽（非金额闭环）: %s" % json.dumps(checks, ensure_ascii=False))
        print("         金额闭环 = 待核实（V4.0 无总造价节点）；占位: 示例文本=%s 0000000000=%s" % (
            pa["示例文本"], pa["0000000000"]))
        for e in errs:
            print("   ERR line %s: %s" % (e["line"], e["message"]))
    jp = os.path.join(OUTDIR, "p5_engine_report.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("REPORT=%s 结构自洽检验=%s（金额闭环仍待核实）" % (jp, all_ok))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
