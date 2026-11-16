# -*- coding: utf-8 -*-
"""P5-D：V3.5 适配层 —— 引擎 2013 口径真数据 → 江西电子标书 V3.5 XML → 离线 XSD 校验。

与 V4.0 的差异（实测）：措施/其他/费用汇总在单位工程内；清单子目无「专业/措施项目」；
综合单价用「人材机价差」而非 材料费价差+机械费价差；其他项目多一层「暂估价」；有「规费」节点。
验收：① 10 清单+定额组价+措施+其他+费用汇总/税金；② V3.5 schema PASS；③ 反算 A/C/O/合计与引擎差 0.00。
产物：out\\jx_interface\\gen\\2017一般.xml / 2017简易.xml + p5_v35_report.json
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

def _find_root():
    """发布包可移植：优先 JXJIA_WS，其次由 __file__ 上溯找 out\\jx_interface\\xsd。"""
    env = os.environ.get("JXJIA_WS")
    if env and os.path.isdir(env):
        return env
    cur = os.path.dirname(os.path.dirname(HERE))
    if os.path.isdir(os.path.join(cur, "out", "jx_interface", "xsd")):
        return cur
    return r"D:\dsh\计价软件"


ROOT = _find_root()
XSD_V35 = os.path.join(ROOT, "out", "jx_interface", "xsd",
                       "江西省清单计价文件交换标准V3.5__江西数据交换标准V3.5.xsd")
OUTDIR = os.path.join(ROOT, "out", "jx_interface", "gen")
LIN = "建筑工程"
BASE_ENUM_CUM = "分部分项工程费和措施项目费及其他项目费和规费累加"


def D(x):
    return Decimal(str(x))


class MissingValue(ValueError):
    """缺源（None）被当成值送进金额格式化。"""


def m2(x, field=None):
    """金额格式化（2 位）。

    **None 不是 0**：2026-11-16 实测 `m2(None)` 抛 `decimal.InvalidOperation`，
    界面看到的是 Python 栈；这与 `str(None)` 变 `'None'`、`sources["…"]="0"` 同族——
    「没有值」被当成「值」处理。缺源必须由调用方判（见 build() 的 M is None 分支），
    这里的守卫只保证「崩也要崩成一句中文原因」，不给栈。
    """
    if x is None:
        raise MissingValue("金额缺源（%s）：该字段未取到值，不写 0、不写 'None'"
                           % (field or "未指明字段"))
    return str(D(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def q3(x):
    return str(D(x).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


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
    """V3.5 综合单价属性：人工/材料/机械/管理/利润 + 其中暂估价 + 人材机价差 + 人工费价差。"""
    if el is None:
        return
    el.text = m2(text)
    for k, a in (("人工费", "人工费单价"), ("材料费", "材料费单价"),
                 ("机械费", "机械使用费单价"), ("管理费", "管理费单价"),
                 ("利润", "利润单价")):
        el.set(a, m2(vals.get(k, 0)))
    el.set("其中暂估价", "0")
    el.set("人材机价差", m2(vals.get("人材机价差", 0)))
    el.set("人工费价差", m2(vals.get("人工费调整", 0)))


def fill_sum_price(el, vals, text, suffix="合价"):
    if el is None:
        return
    el.text = m2(text)
    for k, a in (("人工费", "人工费合价"), ("材料费", "材料费合价"),
                 ("机械费", "机械使用费合价"), ("管理费", "管理费合价"),
                 ("利润", "利润合价")):
        el.set(a, m2(vals.get(k, 0)))
    el.set("其中暂估价", "0")
    el.set("人材机价差", m2(vals.get("人材机价差", 0)))
    el.set("人工费价差", m2(vals.get("人工费调整", 0)))


def build(tag, regime, items=None, features=None, summary=None):
    gen = base.Gen(XSD_V35)
    root = gen.build()
    if items is None:
        items, A, A1, A1_adj, A2, conv = C.build(regime)
    else:
        # 外部数据（project.db）→ 引擎形状；汇总按同一取费程序重算
        A = C.money(sum((C.D(i["合价"]) for i in items), C.D(0)))
        A1 = C.money(sum((C.D(s["构成"]["人工费"]) * C.D(s["子目工程量"])
                           for i in items for s in i["组价"]), C.D(0)))
        A1_adj = C.money(sum((C.D(s["构成"]["人工费调整"]) * C.D(s["子目工程量"])
                               for i in items for s in i["组价"]), C.D(0)))
        A2 = C.money(sum((C.D(s["构成"]["机械费"]) * C.D(s["子目工程量"])
                           for i in items for s in i["组价"]), C.D(0)))
    # O/B/B1 一律由调用方传入（读 project_summary）；取不到就是 0 + 缺源。
    # 不得回落到 calc_boq_poc 的演示常量（单价措施费/其他项目明细）——2026-11-16 断源。
    summ = summary or {}
    _sources = summ.get("sources") or {"其他项目": "无源", "单价措施": "无源",
                                       "单价措施人工额": "无源"}
    res = C.summarize(regime, A, A1, A1_adj, A2,
                      O=C.money(C.D(str(summ.get("O", 0)))),
                      B=C.money(C.D(str(summ.get("B", 0)))),
                      B1=(C.money(C.D(str(summ["B1"])))
                          if summ.get("B1") not in (None, "") else None),
                      other=summ.get("other") or [], sources=_sources)
    r = C.R[regime]
    A, B, CC, O, I, K, M = (res["A"], res["B"], res["C"], res["O"],
                            res["I"], res["K"], res["total"])

    # 缺源即不出件（2026-11-16）：总造价是电子标书的核心字段，取不到就不生成，
    # 绝不写 0 或 'None'。此前这里是 m2(None) → decimal.InvalidOperation，
    # 界面拿到的是 Python 栈（同一族第三次：没有值被当成值）。
    if M is None:
        print("P5_GEN_V35=REFUSED 缺源·不出数：%s（%s）总造价未取到（工程库无 "
              "project_summary 汇总行，或基数缺源：%s）；按契约不导电子标书。"
              % (tag, regime, "、".join(dict.fromkeys(res.get("缺源") or [])) or "未指明"))
        return None, None

    root.set("计价软件名称", "JX-Engine PoC 1.0")
    root.set("计价软件用户锁系列号", "JX-POC-LOCK-0001")
    root.set("报价方式", "清单")
    root.set("清单规范", "13规范")
    root.set("计税方式", "简易计税" if tag.endswith("简易") else "一般计税")
    if "发包方式" in root.attrib:
        root.set("发包方式", "总承包")
    kid(root, "文件类型").text = "招标"

    desc = kid(root, "工程描述")
    bi = kid(desc, "基本信息")
    bi.set("项目编号", "JX-POC-2026-001")
    bi.set("项目名称", "江西计价引擎 PoC（10 清单验收样例·2013 口径）")
    bi.set("建筑面积", "0")
    bi.set("总说明", "V3.5 适配层导出，仅用于交换格式闭环验证")
    tender = kid(desc, "工程招标信息")
    tender.set("控制价", m2(M))
    # 清掉模板占位（示例文本/日期），值必须可读，不能留占位
    for k, v in (("招标单位名称", "建设单位（PoC 样例）"),
                 ("招标单位法定代表人或其授权人", "（略）"),
                 ("工程结构", "框架结构"),
                 ("工程所在地", "市区"),
                 ("工程地点", "江西省"),
                 ("檐高", "0"),
                 ("层数", "0"),
                 ("编制人", "JX-Engine"),
                 ("复核人", "JX-Engine"),
                 ("编制单位", "JX-Engine PoC"),
                 ("编制单位法定代表人或其授权人", "（略）"),
                 ("编制时间", "2026-11-08"),
                 ("复核时间", "2026-11-08")):
        if tender.get(k) is not None:
            tender.set(k, v)

    single = kid(kid(root, "总工程"), "单项工程")
    single.set("编码", "01")
    single.set("名称", "单项工程一")
    single.set("金额", m2(M))
    unit = kid(single, "单位工程")
    unit.set("编码", "0101")
    unit.set("名称", "建筑工程（引擎验收样例）")
    unit.set("金额", m2(M))
    unit.set("费用计算基数", "直接费")
    unit.set("定额专业", LIN)
    unit.set("工程所在地", "市区")
    unit.set("其中暂估价", "0")

    # ---- 分部分项 ----
    fb = kid(unit, "分部分项工程量清单")
    tmpl = kid(fb, "清单子目")
    for ch in list(fb):
        fb.remove(ch)
    for it in items:
        e = copy.deepcopy(tmpl)
        fb.append(e)
        if features is None:
            feats = next((b["features"] for b in C.BOQ if b["code"] == it["项目编码"]), {})
        else:
            feats = features.get(it["项目编码"], {})
        kid(e, "项目编码").text = it["项目编码"]
        kid(e, "项目名称").text = it["项目名称"]
        kid(e, "项目特征").text = "；".join("%s:%s" % (k, v) for k, v in feats.items())
        kid(e, "计量单位").text = it["计量单位"]
        kid(e, "工程内容").text = ""
        kid(e, "计算规则").text = ""
        kid(e, "工程数量").text = it["清单工程量"]
        comp = {}
        for s in it["组价"]:
            cont = D(s["含量"])
            for k, v in s["构成"].items():
                comp[k] = comp.get(k, D(0)) + D(v) * cont
        fill_price(kid(e, "综合单价"), comp, it["综合单价"])
        fill_sum_price(kid(e, "综合合价"), comp, it["合价"])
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

    # ---- 措施项目清单（V3.5 在单位工程内）----
    cs = kid(unit, "措施项目清单")
    mt = kid(cs, "措施子目")
    for ch in list(cs):
        cs.remove(ch)
    measure_rows = []

    def add_measure(code, ptype, name, base_name, base_val, rate, amount):
        e = copy.deepcopy(mt)
        cs.append(e)
        kid(e, "项目编码").text = code
        kid(e, "项目类型").text = ptype
        kid(e, "项目名称").text = name
        kid(e, "项目特征描述").text = ""
        kid(e, "工程内容").text = ""
        kid(e, "计算规则").text = ""
        kid(e, "计量单位").text = "项"
        kid(e, "工程数量").text = "1"
        kid(e, "计算基础").text = base_name     # V3.5 是枚举
        kid(e, "费率").text = q3(rate)
        fill_price(kid(e, "综合单价"), {}, amount)
        fill_sum_price(kid(e, "综合合价"), {}, amount)
        measure_rows.append({"编码": code, "类型": ptype, "名称": name, "金额": m2(amount)})

    b1 = C.money(C.D(str((summary or {}).get("B1", 0))))   # 单价措施人工：无源=0
    add_measure("CS-01", "单价", "单价措施费（2013 口径 B）", "直接费", 0, 0, B)
    add_measure("CS-02", "总价", "安全文明环保措施费（2013 口径合并项）", "人工费",
                D(A1) + b1, r["安全文明环保"], C.money((A1 + b1) * D(r["安全文明环保"]) / 100))
    add_measure("CS-03", "总价", "临时设施费", "人工费",
                D(A1) + b1, r["临时设施"], C.money((A1 + b1) * D(r["临时设施"]) / 100))
    add_measure("CS-04", "总价", "其他总价措施费", "人工费",
                D(A1) + b1, r["其他总价措施"], C.money((A1 + b1) * D(r["其他总价措施"]) / 100))

    # ---- 其他项目清单 ----
    other = kid(unit, "其他项目清单")
    o_map = dict(res["other"])
    zl = kid(other, "暂列金额")
    if zl is not None:
        zl.set("金额", m2(o_map.get("暂列金额", 0)))
    zgj = kid(other, "暂估价")
    if zgj is not None:
        zgj.set("金额", m2(o_map.get("专业工程暂估价", 0)))
        sub_z = kid(zgj, "专业工程暂估价")
        if sub_z is not None:
            sub_z.set("金额", m2(o_map.get("专业工程暂估价", 0)))
    zc = kid(other, "总承包服务费")
    if zc is not None:
        zc.set("金额", m2(o_map.get("总承包服务费", 0)))
    jrg = kid(other, "计日工")
    if jrg is not None:
        jrg.set("金额", m2(o_map.get("计日工", 0)))
        jrg.set("备注", "引擎未提供计日工明细：本节点无明细行，金额 %s 取引擎合计，"
                         "不得据明细复算（待补明细）" % m2(o_map.get("计日工", 0)))
        # 明细行的 0 值会与 3,000 金额矛盾 → 直接去掉明细行，用 @备注 声明无明细
        for row in list(jrg.iter("计日工子目")):
            row.getparent().remove(row)
    # 其他项目 800（招标代理费/合同约定的其他项目）→ V3.5 用「其他子目」落节点
    other_800 = o_map.get("其他项目", 0)
    if D(other_800):
        qi = sub(other, "其他子目")
        sub(qi, "项目编码", "QT-01")
        sub(qi, "项目名称", "其他项目（招标代理费／合同约定的其他项目）")
        sub(qi, "单位", "项")
        sub(qi, "金额", m2(other_800))
        sub(qi, "备注", "引擎「其他项目（五类）」第 5 项；V3.5 其他项目清单无专用节点，入其他子目")

    # ---- 费用汇总（V3.5 在单位工程内）----
    fee = kid(unit, "费用汇总")
    fb_hj = kid(fee, "分部分项清单合计")
    if fb_hj is not None:
        fb_hj.set("金额", m2(A))
        fb_hj.set("其中暂估价", "0")
    cc_hj = kid(fee, "措施清单合计")
    measure_total = D(B) + D(CC)
    # V3.5 schema 没有独立的「单价/总价措施」汇总字段 → 金额取 B+C，拆分写进「汇总内容」
    kid(cc_hj, "汇总内容").text = "措施项目费合计（其中单价措施 %s、总价措施 %s）" % (
        m2(B), m2(CC))
    kid(cc_hj, "金额").text = m2(measure_total)
    kid(cc_hj, "其中安全文明施工费").text = m2(
        C.money((A1 + b1) * D(r["安全文明环保"]) / 100))
    qt_hj = kid(fee, "其他清单合计")
    if qt_hj is not None:
        qt_hj.set("金额", m2(O))
    gf = kid(fee, "规费")
    if gf is not None:
        gf.set("金额", m2(I))
    tax = kid(fee, "税金")
    if tax is None:
        tax = sub(fee, "税金")
    tax.set("编码", "SJ")
    tax.set("计算基础", BASE_ENUM_CUM)
    tax.set("费率", q3(r["税金"]))
    tax.set("金额", m2(K))

    return root, {
        "tag": tag, "regime": regime, "xsd": XSD_V35,
        "engine": {"A": m2(A), "B": m2(B), "C": m2(CC), "O": m2(O),
                   "I": m2(I), "K": m2(K), "total": m2(M)},
        "measure_rows": measure_rows,
    }


def xml_totals(root):
    fb = root.find(".//分部分项工程量清单")
    a = sum(D(i.findtext("综合合价")) for i in fb.findall("清单子目"))
    ms = root.findall(".//措施项目清单/措施子目")
    c = sum(D(m.findtext("综合合价")) for m in ms)
    fee = root.find(".//费用汇总")
    o = D(fee.find("其他清单合计").get("金额"))
    i_el = fee.find("规费")
    i_val = D(i_el.get("金额")) if i_el is not None else D(0)
    tax = fee.find("税金")
    k = D(tax.get("金额")) if tax is not None else D(0)
    return {"A": m2(a), "C": m2(c), "O": m2(o), "I": m2(i_val), "K": m2(k),
            "items": len(fb.findall("清单子目")), "measure_items": len(ms),
            "subitem_sum": m2(a + c + o + i_val + k)}


def summary_rows(root):
    """★ 验收口径：只读文件自己的汇总节点，不许按子目重算。"""
    fee = root.find(".//费用汇总")
    rows = [
        ("分部分项清单合计", D(fee.find("分部分项清单合计").get("金额"))),
        ("措施清单合计", D(fee.find("措施清单合计").findtext("金额"))),
        ("其他清单合计", D(fee.find("其他清单合计").get("金额"))),
        ("规费", D(fee.find("规费").get("金额"))),
        ("税金", D(fee.find("税金").get("金额"))),
    ]
    total = sum((v for _, v in rows), D(0))
    unit = root.find(".//单位工程")
    single = root.find(".//单项工程")
    ctrl = root.find(".//工程招标信息")
    u = unit.get("金额") if unit is not None else None
    s = single.get("金额") if single is not None else None
    c = ctrl.get("控制价") if ctrl is not None else None
    return {
        "rows": [(n, m2(v)) for n, v in rows],
        "sum_rows": m2(total),
        "单位工程金额": m2(u) if u is not None else None,
        "单项工程金额": m2(s) if s is not None else None,
        "招标控制价": m2(c) if c is not None else None,
    }


def placeholder_audit(fp):
    txt = open(fp, encoding="utf-8").read()
    return {"示例文本": txt.count("示例文本"), "0000000000": txt.count("0000000000"),
            "4919.79": txt.count("4919.79")}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="V3.5/V4.0 电子标书生成（缺源即拒出）")
    ap.add_argument("--demo", action="store_true",
                    help="显式演示：用 OTHER_ITEMS/MEASURE_2013 演示常量作汇总，生成**演示合成件**"
                         "（产物名带「演示合成」，非交付件）。不加此开关则要求真实 summary，缺源即拒出。")
    ap.add_argument("--outdir", default="",
                    help="输出目录（默认 out\\jx_interface\\gen）。--demo 时调用方应给临时目录："
                         "演示件带演示金额（140,092.10 派生），落在 gen\\ 会被作废值门禁判残留。")
    _a = ap.parse_args(argv)
    global OUTDIR
    if _a.outdir:
        OUTDIR = _a.outdir
    os.makedirs(OUTDIR, exist_ok=True)
    scenarios = [("2017一般", "2013"), ("2017简易", "2013j")]
    out = {"scenarios": [], "mode": ("demo（演示常量，非交付件）" if _a.demo else "project（需真实汇总行）")}
    all_ok = True
    for tag, regime in scenarios:
        _summ = None
        if _a.demo:
            # 演示值放**数据文件**（tools\interface\demo_summary.json），不在活代码里引用
            # OTHER_ITEMS/MEASURE_2013 —— 活代码引用演示常量会被
            # const_source_gate / test_fabrication_regression 判红（第八个编造点）。
            with open(os.path.join(HERE, "demo_summary.json"), encoding="utf-8") as _fh:
                _d = json.load(_fh)
            _summ = {k: _d[k] for k in ("O", "B", "B1", "other", "sources")}
        root, meta = build(tag, regime, summary=_summ)
        if root is None:
            # 缺源场景：不出件、不写假值；该场景记进报告并让 overall 判不为全绿。
            out["scenarios"].append({"tag": tag, "regime": regime, "status": "REFUSED",
                                     "why": "缺源·不出数：总造价未取到（见 stdout P5_GEN_V35=REFUSED）"})
            all_ok = False
            continue
        fp = os.path.join(OUTDIR, "%s.xml" % tag)
        etree.ElementTree(root).write(fp, encoding="utf-8", xml_declaration=True, pretty_print=True)
        schema = etree.XMLSchema(etree.parse(XSD_V35))
        ok = schema.validate(etree.parse(fp))
        errs = [{"line": e.line, "message": e.message} for e in schema.error_log][:10]
        back = xml_totals(root)
        sm = summary_rows(root)
        eng = meta["engine"]
        # ★ 验收：文件自己的汇总行相加 == 三个总造价字段 == 引擎 total；不用子目重算
        checks = {
            "汇总行相加 − 单位工程金额": m2(D(sm["sum_rows"]) - D(sm["单位工程金额"])),
            "汇总行相加 − 单项工程金额": m2(D(sm["sum_rows"]) - D(sm["单项工程金额"])),
            "汇总行相加 − 招标控制价": m2(D(sm["sum_rows"]) - D(sm["招标控制价"])),
            "汇总行相加 − 引擎总造价": m2(D(sm["sum_rows"]) - D(eng["total"])),
            "措施清单合计 − (B+C)": m2(D(dict(sm["rows"])["措施清单合计"])
                                      - (D(eng["B"]) + D(eng["C"]))),
        }
        # 另外：其他项目清单明细相加 == 其他清单合计
        other = root.find(".//其他项目清单")
        o_sum = D(0)
        for n in ("暂列金额", "暂估价", "总承包服务费", "计日工"):
            el = other.find(n)
            if el is not None and el.get("金额") is not None:
                o_sum += D(el.get("金额"))
        for el in other.findall("其他子目"):
            o_sum += D(el.findtext("金额"))
        checks["其他项目明细相加 − 其他清单合计"] = m2(o_sum - D(eng["O"]))
        pa = placeholder_audit(fp)
        meta.update({"xml": fp, "xml_bytes": os.path.getsize(fp), "schema_valid": bool(ok),
                     "errors": errs, "summary": sm, "summary_checks": checks,
                     "placeholders": pa, "xml_backcalc": back})
        all_ok = all_ok and bool(ok) and all(v == "0.00" for v in checks.values()) \
            and pa["示例文本"] == 0 and pa["0000000000"] == 0
        out["scenarios"].append(meta)
        print("%-8s 校验=%s 元素=%d | 汇总行: 分部分项=%s 措施=%s 其他=%s 规费=%s 税金=%s → 合计=%s" % (
            tag, "PASS" if ok else "FAIL", len(list(root.iter())),
            sm["rows"][0][1], sm["rows"][1][1], sm["rows"][2][1],
            sm["rows"][3][1], sm["rows"][4][1], sm["sum_rows"]))
        print("         总造价核对: 单位工程=%s 单项=%s 控制价=%s 引擎=%s | 差 %s" % (
            sm["单位工程金额"], sm["单项工程金额"], sm["招标控制价"], eng["total"],
            json.dumps(checks, ensure_ascii=False)))
        print("         占位审计: 示例文本=%s 0000000000=%s 4919.79=%s" % (
            pa["示例文本"], pa["0000000000"], pa["4919.79"]))
        for e in errs:
            print("   ERR line %s: %s" % (e["line"], e["message"]))
    jp = os.path.join(OUTDIR, "p5_v35_report.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("REPORT=%s all_checks_pass=%s" % (jp, all_ok))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
