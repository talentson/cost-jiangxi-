# -*- coding: utf-8 -*-
"""从 project.db 生成江西电子标书 XML（V3.5 适配层），并做 XSD 校验 + 反算对账。

替代「固定 10 清单合成工程」：数据来自 CLI 建的 project.db（清单/子目/换算/取费）。
V3.5 只装 2013 口径（13清单）；若项目是 2024 口径，显式拒绝（2024 数据仅候选、待核实）。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\interface\\p5_from_project.py --dir out\\demo_project
"""

import argparse
import copy
import json
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(WS, "tools", "engine"))

from lxml import etree  # noqa: E402

import calc_boq_poc as C  # noqa: E402
import direct_source as DS  # noqa: E402
import p5_gen_v35 as P5  # noqa: E402
import quota_lib  # noqa: E402 定额名称/单位取真实库（C.QUOTA 是 PoC 常量表，真实子目 KeyError）


# V3.5 schema：子目编码定义 = 字符型 maxLength 20（无 pattern，但中文/长文本一律不放行）。
# 导出侧单点兜底：库里的 seq 可能是表尾说明行（如「注：材料（工程设备）暂估单价…此处不汇总。」）、
# 旧库脏值、外部导入残留，数据侧解析修了也挡不住已在库里的旧数据 → 编码一律过这道闸。
CODE_MAXLEN = 20
CODE_RE = re.compile(r"^[0-9A-Za-z.\-]{1,%d}$" % CODE_MAXLEN)


def code_ok(s):
    return bool(CODE_RE.match((s if s is not None else "").strip()))


def safe_code(prefix, raw, idx, warns, where):
    """返回合规的 项目编码：原值合规就原样用；不合规退回「前缀+序号」并留 warning。"""
    s = ("" if raw is None else str(raw)).strip()
    cand = "%s%s" % (prefix, s)
    if CODE_RE.match(cand):
        return cand
    fb = "%s%d" % (prefix, idx)
    warns.append({"位置": where, "原序号": s, "降级编码": fb,
                  "原因": "不满足 ^[0-9A-Za-z.\\-]{1,20}$（候选长度 %d）" % len(cand)})
    return fb


TAX_UNCONFIRMED_MSG = (
    "计税待确认（TAX_UNCONFIRMED）：本项目未确认「一般计税/简易计税」，电子标书不导出。\n"
    "先确认：jxjia confirm-tax --dir <项目> --tax 一般|简易 --basis \"合同条款或工程所在地\" --by <确认人>")


def load_db(proj):
    db = os.path.join(proj, "project.db")
    if not os.path.exists(db):
        raise SystemExit("缺 project.db：%s" % db)
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    proj_row = con.execute("select * from project limit 1").fetchone()
    # 计税确认门禁：未确认（含旧库无确认列）一律阻断导出
    keys = proj_row.keys() if proj_row is not None else []
    if ("tax_confirmed_by" not in keys
            or not proj_row["tax_confirmed_by"]
            or not proj_row["tax_confirmed_at"]):
        con.close()
        raise SystemExit(TAX_UNCONFIRMED_MSG)
    items = []
    for r in con.execute("select * from boq_item order by id"):
        subs = []
        for s in con.execute("select * from boq_subitem where item_id=? order by id",
                             (r["id"],)):
            # 换算：带上 target/coef，且排除已撤销（status<>'revoked'，与 CLI 的
            # _rule_convs 同语义）。旧写法只取 status='active' 且只拿 cv_id，
            # 于是「draft（待单价重算）」的真规则取不到、系数也乘不上。
            _cc = [x[1] for x in con.execute("PRAGMA table_info(conversion_instance)")]
            if all(c in _cc for c in ("rule_uid", "target", "coef")):
                cvs = [(x["cv_id"], x["target"], x["coef"]) for x in con.execute(
                    "select cv_id,target,coef from conversion_instance where item_id=?"
                    " and quota_code=? and status<>'revoked' order by id",
                    (r["id"], s["quota_code"]))]
            else:
                cvs = []
            subs.append((s["quota_code"], str(s["content"]), cvs))
        items.append({"code": r["code"], "name": r["name"], "unit": r["unit"],
                      "qty": str(r["qty"]), "subs": subs})
    con.close()
    return proj_row, items


def _cv_ids(cvs):
    """(cv_id, target, coef) → [cv_id]（C.apply_conversions 只认 cv_id）。"""
    out = []
    for x in cvs or []:
        if isinstance(x, (list, tuple)):
            out.append(x[0])
        else:
            out.append(x)
    return out


def engine_rows(items, regime):
    """把 db 行算成引擎形状（与 calc_boq_poc.build 输出同构）。

    消耗量取自**真实定额库**（quota_lib），PoC 常量表 C.QUOTA 只做兜底：
    2026-11-16 实测 p5_from_project 直接调 `C.apply_conversions(quota,…)`，
    而它第 215 行只认 C.QUOTA 那 11 个演示子目 —— 真实子目拿到空消耗量，
    `unit_price(空)` 得 0，于是 XML 里清单子目综合合价全是 `0.00`（写假值，非缺源）。
    返回 (rows, 未计价子目列表)；有未计价的，上层必须不出件（电子标书不能少条目）。
    """
    out = []
    missing = []
    for it in items:
        subs, amount = [], C.D(0)
        for quota, content, cvs in it["subs"]:
            traces = []
            cons = quota_lib.consumption(quota)[0]
            if cons is None:
                # 兜底：PoC 样例的演示子目（走常量表，并保留它自己的换算语义）
                cons, traces, checks, _ = C.apply_conversions(quota, _cv_ids(cvs), regime)
                if not cons:
                    missing.append("%s→%s" % (it["code"], quota))
                    subs.append({"子目": quota, "名称": "缺源·库内无此定额",
                                 "定额单位": "—", "含量": content,
                                 "子目工程量": "缺源", "换算": [],
                                 "校验": {"定额存在": "MISS"},
                                 "定额单位金额": "缺源", "构成": {},
                                 "子目金额": "缺源"})
                    continue
            else:
                checks = {"定额存在": "OK", "来源": "sjms_quota.quota"}
                # 换算按 CLI 同语义乘到目标费用项（人工/材料/机械）
                for _cv, target, coef in cvs:
                    if not target or coef in (None, ""):
                        continue
                    hit = [c for c in cons if c["kind"] == target]
                    if not hit:
                        traces.append({"换算ID": _cv, "源": "conversion_instance",
                                       "类型": "换算不适用", "对象": target,
                                       "校验": "该定额无 %s 项，换算不适用" % target})
                        continue
                    for c in hit:
                        before = c["price"]
                        c["price"] = C.money(c["price"] * C.D(str(coef)))
                        traces.append({"换算ID": _cv, "源": "conversion_instance",
                                       "类型": "系数换算",
                                       "对象": "%s %s" % (c["kind"], c["name"]),
                                       "前": str(before), "后": str(c["price"]),
                                       "系数": str(coef), "规则": "系数换算",
                                       "校验": "目标费用项 × 系数"})
            up = C.unit_price(cons, regime)
            sub_qty = C.money(C.D(it["qty"]) * C.D(content))
            sub_amount = C.money(up["金额"] * sub_qty)
            amount += sub_amount
            _q = quota_lib.lookup(quota)
            subs.append({"子目": quota,
                         "名称": _q["name"] if _q else "缺源·库内无此定额",
                         "定额单位": _q["unit"] if _q else "—", "含量": content,
                         "子目工程量": str(sub_qty), "换算": traces, "校验": checks,
                         "定额单位金额": str(up["金额"]),
                         "构成": {k: str(v) for k, v in up.items() if k != "金额"},
                         "子目金额": str(sub_amount)})
        up_total = C.money(amount / C.D(it["qty"])) if C.D(it["qty"]) else C.D(0)
        amt = C.money(up_total * C.D(it["qty"]))
        out.append({"项目编码": it["code"], "项目名称": it["name"],
                    "计量单位": it["unit"], "清单工程量": it["qty"],
                    "组价": subs, "清单金额": str(amt),
                    "综合单价": str(up_total), "合价": str(amt)})
    return out, missing


def load_direct(con):
    """入口 B 直价数据（2026-11-10 第二版，Chief 契约）。

    金额五个组成部分一律取表-04 汇总行（project_summary）；明细表只用于「能否复算」判定。
    汇总行缺失 / 汇总有金额而明细缺失 → 缺源清单非空，调用方必须拒出。
    判据与 cli.compute_direct 共用 engine/direct_source.py。
    """
    cols = {d[1] for d in con.execute("pragma table_info(boq_item)")}
    if "ref_price" not in cols:
        return None
    items, skipped = [], []
    for r in con.execute("select code,name,unit,qty,ref_price,ref_amount,feature"
                         " from boq_item order by id"):
        price, amt = r["ref_price"], r["ref_amount"]
        if amt is None and price is not None and r["qty"] is not None:
            amt = C.D(price) * C.D(r["qty"])
        if amt is None:
            # 源表量/单价/合价有缺口：显式跳过并记录，不得当 0 计入
            skipped.append({"code": r["code"], "name": r["name"],
                            "reason": "源表量为空或单价/合价无值"})
            continue
        amt = C.D(amt)
        items.append({"code": r["code"], "name": r["name"], "unit": r["unit"],
                      "qty": r["qty"], "price": C.D(price or 0), "amount": amt,
                      "feature": r["feature"] or ""})
    if not items:
        return None
    mcols = {d[1] for d in con.execute("pragma table_info(measure_item)")}
    if "level" in mcols:
        # 表-11 顶层(1)+单价措施(2)；子项(3)不重复计
        measures = [dict(r) for r in con.execute(
            "select code,name,amount,base from measure_item where level in (1,2)")]
    else:
        measures = [dict(r) for r in con.execute(
            "select code,name,amount,base from measure_item")]
    others = [dict(r) for r in con.execute("select seq,name,amount from other_item")]

    f = DS.facts(con, C.D)
    ev = DS.evaluate(f, C.D, C.money)
    A, M, O, I, K = ev["A"], ev["M"], ev["O"], ev["I"], ev["K"]
    total = ev["total"]                    # 下浮后（有登记时）
    total_before = ev["下浮前总造价"]
    discount = ev["下浮"]
    dflags = ev["下浮flags"]
    source_total = ev["source_total"]
    gf = f["gf"]
    detect_ok = source_total is not None and ev["tax_base_src"] is not None
    if ev["lack"]:
        total_status = "待核实（缺源即拒出：%s）" % "；".join(ev["lack"])
    elif ev["明细差异"]:
        total_status = "待核实（汇总与明细不一致：%s）" % "；".join(ev["明细差异"])
    elif (discount or {}).get("系数"):
        if discount.get("已解释"):
            total_status = "待核实（下浮后金额＝表-04；下浮系数 %s 依据待核实）" % discount["系数"]
        else:
            total_status = "待核实（下浮后金额与表-04 不符：差 %s）" % discount.get("源表差_下浮后")
    elif "DISCOUNT_UNEXPLAINED" in dflags:
        total_status = ("待核实（DISCOUNT_UNEXPLAINED：表-04 比下浮前少 %s，未登记下浮系数）"
                        % C.money(total_before - (source_total or C.D(0))))
    elif abs(source_total - total) <= C.D("0.02"):
        total_status = "可用"
    else:
        total_status = "待核实（总造价与重算不符）"
    source_total_status = total_status
    return {"items": items, "measures": measures, "others": others,
            "A": A, "M": M, "O": O, "I": I, "K": K, "total": total,
            "下浮前总造价": total_before, "下浮率": (discount or {}).get("系数"),
            "下浮后总造价": C.money(total) if (discount or {}).get("系数") else None,
            "下浮额": (discount or {}).get("下浮额"),
            "下浮": discount, "下浮flags": dflags,
            "tax_base": ev["tax_base"], "tax_rate": ev["tax_rate"],
            "tax_base_src": ev["tax_base_src"], "tax_rate_src": ev["tax_rate_src"],
            "tax_computed": ev["tax_computed"],
            "gf_base": C.D(gf["base"]) if gf and gf["base"] is not None else None,
            "gf_rate": C.D(gf["rate"]) if gf and gf["rate"] is not None else None,
            "source_total": source_total,
            "缺源清单": ev["lack"], "组成项有源": ev["src_state"],
            "汇总行": ev["汇总行"], "明细差异": ev["明细差异"],
            "未计入清单": skipped,
            "detect_ok": detect_ok, "mix": None,
            "总造价状态": total_status, "源表总造价状态": source_total_status}


def _classify_fee_row(base, rate, amount):
    """V2 硬规矩：computed（基数×费率复算）/ copied_from_source（照抄）/ not_recomputable（缺证）。"""
    if amount is None:
        return "not_recomputable", "无源金额"
    if base is not None and rate is not None:
        calc = C.D(base) * C.D(rate) / 100
        if abs(C.D(calc) - C.D(amount)) <= C.D("0.01"):
            return "computed", "基数 %s × 费率 %s%% = %s" % (
                C.D(base), C.D(rate), C.money(calc))
        return "not_recomputable", "基数×费率=%s 与源金额 %s 不符" % (C.money(calc), C.D(amount))
    return "copied_from_source", "源表无计算基础/费率，照抄金额"


def _fee_rows(d):
    """直价费用行 + 复算来源标注。"""
    def row(code, name, amt, base, rate, note, source=None):
        src, why = _classify_fee_row(base, rate, amt)
        if source:
            src = source
        return {"费用代号": code, "名称": name, "金额": C.money(amt),
                "计算基础": str(base) if base is not None else None,
                "费率": str(rate) if rate is not None else None,
                "source": src, "依据": why, "备注": note}

    rows = [
        row("一", "分部分项工程费", d["A"], None, None,
            "照抄表-04 汇总行；明细量×单价=合价 校验（不标 computed）"),
        row("三", "措施项目费", d["M"], None, None, "照抄表-04 汇总行（措施项目合计）"),
        row("四", "其他项目费", d["O"], None, None, "照抄表-04 汇总行（其他项目，源行空→0）"),
        row("五", "规费", d["I"], d.get("gf_base"), d.get("gf_rate"),
            "照抄表-04 汇总行（规费）；表-13 明细行"),
        row("六", "税金", d["K"],
            d["tax_base"] if d.get("tax_computed") else None,
            d.get("tax_rate_src"), "表-04 税金行；明细基数×费率复算"),
        {"费用代号": "七", "名称": "工程总造价", "金额": C.money(d["total"]),
         "计算基础": None, "费率": None, "source": "computed",
         "依据": "= 一＋三＋四＋五＋六 相加"
                 + ("；再下浮 %s" % d["下浮率"] if d.get("下浮率") else ""),
         "备注": ("下浮前 %s × %s = %s（下浮系数依据待核实）"
                  % (C.money(d["下浮前总造价"]), d["下浮率"], C.money(d["total"])))
                 if d.get("下浮率") else None},
    ]
    return rows


def _direct_xml(proj_row, d):
    """按 V3.5 结构生成直价 XML：清单综合单价直接填，措施/规费/税金取表-11/13。"""
    gen = P5.base.Gen(P5.XSD_V35)
    root = gen.build()
    root.set("计价软件名称", "JX-Engine PoC 1.0（直价入口 B）")
    root.set("计价软件用户锁系列号", "JX-POC-LOCK-0001")
    root.set("报价方式", "清单")
    root.set("清单规范", "13规范")
    root.set("计税方式", "简易计税" if (proj_row["tax_method"] or "").startswith("简易")
             else "一般计税")
    if "发包方式" in root.attrib:
        root.set("发包方式", "总承包")
    P5.kid(root, "文件类型").text = "招标"
    desc = P5.kid(root, "工程描述")
    bi = P5.kid(desc, "基本信息")
    bi.set("项目编号", "JX-REAL-%s" % (proj_row["id"] or 1))
    bi.set("项目名称", proj_row["name"] or "真实工程")
    bi.set("建筑面积", "0")
    _note = "直价计费入口 B：清单综合单价直接计价，措施/规费/税金取自审核书表-11/13"
    if d.get("下浮率"):
        _note += ("；下浮 %s：下浮前 %s → 下浮后 %s（下浮系数合同/招标依据待核实）"
                  % (d["下浮率"], P5.m2(d["下浮前总造价"]), P5.m2(d["total"])))
    if d.get("总造价状态", "可用") != "可用":
        _note += "；总造价状态：%s" % d.get("总造价状态")
    bi.set("总说明", _note)
    tender = P5.kid(desc, "工程招标信息")
    tender.set("控制价", P5.m2(d["total"]))
    for k, v in (("招标单位名称", "建设单位（PoC 样例）"),
                 ("招标单位法定代表人或其授权人", "（略）"),
                 ("工程结构", "框架结构"), ("工程所在地", "市区"), ("工程地点", "江西省"),
                 ("檐高", "0"), ("层数", "0"), ("编制人", "JX-Engine"),
                 ("复核人", "JX-Engine"), ("编制单位", "JX-Engine PoC"),
                 ("编制单位法定代表人或其授权人", "（略）"),
                 ("编制时间", "2026-11-09"), ("复核时间", "2026-11-09")):
        if tender.get(k) is not None:
            tender.set(k, v)
    single = P5.kid(P5.kid(root, "总工程"), "单项工程")
    single.set("编码", "01")
    single.set("名称", "单项工程一")
    single.set("金额", P5.m2(d["total"]))
    unit = P5.kid(single, "单位工程")
    prefix = (d["items"][0]["code"] or "")[:2]
    spec = {"01": "建筑工程", "04": "市政建筑工程", "03": "通用安装工程"}.get(prefix, "建筑工程")
    unit.set("编码", "0101")
    unit.set("名称", "%s（直价入口 B）" % (proj_row["name"] or "真实工程"))
    unit.set("金额", P5.m2(d["total"]))
    unit.set("费用计算基数", "直接费")
    unit.set("定额专业", spec)
    unit.set("工程所在地", "市区")
    unit.set("其中暂估价", "0")
    fb = P5.kid(unit, "分部分项工程量清单")
    tmpl = P5.kid(fb, "清单子目")
    for ch in list(fb):
        fb.remove(ch)
    warns = d.setdefault("导出警告", [])
    for i, it in enumerate(d["items"], 1):
        e = copy.deepcopy(tmpl)
        fb.append(e)
        P5.kid(e, "项目编码").text = safe_code("", it["code"], i, warns, "分部分项工程量清单")
        P5.kid(e, "项目名称").text = it["name"] or ""
        P5.kid(e, "项目特征").text = (it["feature"] or "")[:500]
        P5.kid(e, "计量单位").text = it["unit"] or ""
        P5.kid(e, "工程内容").text = ""
        P5.kid(e, "计算规则").text = ""
        P5.kid(e, "工程数量").text = P5.m2(it["qty"] or 0)
        # 直价：综合单价/合价直接填；人工/材料等构成项审核书未给 → 置 0 并留痕说明
        P5.fill_price(P5.kid(e, "综合单价"), {}, it["price"])
        P5.fill_sum_price(P5.kid(e, "综合合价"), {}, it["amount"])
        det = P5.kid(e, "清单明细")
        for ch in list(det):
            det.remove(ch)
    # 措施（表-11 一级项）
    cs = P5.kid(unit, "措施项目清单")
    mt = P5.kid(cs, "措施子目")
    for ch in list(cs):
        cs.remove(ch)
    for i, m in enumerate(d["measures"], 1):
        e = copy.deepcopy(mt)
        cs.append(e)
        P5.kid(e, "项目编码").text = safe_code("", m["code"], i, warns, "措施项目清单")
        P5.kid(e, "项目类型").text = "总价"
        P5.kid(e, "项目名称").text = m["name"] or ""
        P5.kid(e, "项目特征描述").text = ""
        P5.kid(e, "工程内容").text = ""
        P5.kid(e, "计算规则").text = ""
        P5.kid(e, "计量单位").text = "项"
        P5.kid(e, "工程数量").text = "1"
        P5.kid(e, "计算基础").text = "人工费" if "人工" in str(m.get("base") or "") else "直接费"
        P5.kid(e, "费率").text = "0"
        P5.fill_price(P5.kid(e, "综合单价"), {}, m["amount"] or 0)
        P5.fill_sum_price(P5.kid(e, "综合合价"), {}, m["amount"] or 0)
    # 其他项目（表-12 一级项）
    other = P5.kid(unit, "其他项目清单")
    for i, o in enumerate(d["others"], 1):
        qi = P5.sub(other, "其他子目")
        raw = "" if o["seq"] is None else str(o["seq"]).strip()
        code = safe_code("QT-", raw, i, warns, "其他项目清单/其他子目")
        P5.sub(qi, "项目编码", code)
        nm, note = (o["name"] or "").strip(), "来源：表-12 其他项目清单"
        if not code_ok("QT-" + raw):
            # 表尾说明行/脏序号：不丢信息，原文进备注，行仍以合法编码落 XML
            if not nm:
                nm = "说明行（表-12 表尾）"
            note = ("来源：表-12 其他项目清单；原序号原文「%s」不满足 V3.5 项目编码规则，"
                    "已按序号兜底为 %s" % (raw[:120], code))
        P5.sub(qi, "项目名称", nm[:200])
        P5.sub(qi, "单位", "项")
        P5.sub(qi, "金额", P5.m2(o["amount"] or 0))
        P5.sub(qi, "备注", note)
    # 费用汇总
    fee = P5.kid(unit, "费用汇总")
    fb_hj = P5.kid(fee, "分部分项清单合计")
    fb_hj.set("金额", P5.m2(d["A"]))
    fb_hj.set("其中暂估价", "0")
    cc = P5.kid(fee, "措施清单合计")
    P5.kid(cc, "汇总内容").text = "措施项目费合计（表-11 一级项）"
    P5.kid(cc, "金额").text = P5.m2(d["M"])
    P5.kid(cc, "其中安全文明施工费").text = P5.m2(
        next((m["amount"] for m in d["measures"] if "安全文明" in (m["name"] or "")), 0))
    qt = P5.kid(fee, "其他清单合计")
    qt.set("金额", P5.m2(d["O"]))
    gf = P5.kid(fee, "规费")
    gf.set("金额", P5.m2(d["I"]))
    tax = P5.kid(fee, "税金") or P5.sub(fee, "税金")
    tax.set("编码", "SJ")
    tax.set("计算基础", "分部分项工程费和措施项目费及其他项目费和规费累加")
    tax.set("费率", P5.q3(d["tax_rate"]))
    tax.set("金额", P5.m2(d["K"]))
    # 下浮（V3.5 费用汇总允许「其他费用子目」）：金额为负数，使汇总行相加=下浮后总造价
    disc = d.get("下浮") or {}
    if disc.get("系数") and disc.get("下浮额") is not None:
        oth = P5.sub(fee, "其他费用子目")
        P5.sub(oth, "费用编码", "XF")
        P5.sub(oth, "汇总内容", "下浮 %s（系数 %s，依据待核实）"
              % (disc.get("下浮率") or "5.5%", disc["系数"]))
        P5.sub(oth, "计算基础", "直接费")
        P5.sub(oth, "费率", "0")
        P5.sub(oth, "金额", P5.m2(-C.D(disc["下浮额"])))
        P5.sub(oth, "其中暂估价", "0")
    return root


def _export_direct(proj_row, d, out_dir):
    from lxml import etree
    root = _direct_xml(proj_row, d)
    os.makedirs(out_dir, exist_ok=True)
    fp = os.path.join(out_dir, "电子标书_V3.5.xml")
    etree.ElementTree(root).write(fp, encoding="utf-8", xml_declaration=True, pretty_print=True)
    schema = etree.XMLSchema(etree.parse(P5.XSD_V35))
    ok = schema.validate(etree.parse(fp))
    errs = [{"line": e.line, "message": e.message} for e in schema.error_log][:5]
    rows = {
        "分部分项清单合计": d["A"], "措施清单合计": d["M"], "其他清单合计": d["O"],
        "规费": d["I"], "税金": d["K"],
    }
    _dc = d.get("下浮") or {}
    if _dc.get("系数") and _dc.get("下浮额") is not None:
        rows["下浮"] = -C.D(_dc["下浮额"])
    unit = root.find(".//单位工程")
    total_file = C.D(unit.get("金额"))
    row_sum = sum(rows.values(), C.D(0))
    checks = {
        "schema": bool(ok),
        "汇总行相加=文件总造价": P5.m2(row_sum - total_file),
        "总造价=直价计费合计": P5.m2(total_file - d["total"]),
    }
    good = checks["schema"] and checks["汇总行相加=文件总造价"] == "0.00" \
        and checks["总造价=直价计费合计"] == "0.00"
    print("PROJECT=%s items=%d mode=direct" % (proj_row["name"], len(d["items"])))
    for w in d.get("导出警告") or []:
        print("  WARN_CODE_FALLBACK %s 原序号=%r → %s（%s）"
              % (w["位置"], w["原序号"], w["降级编码"], w["原因"]))
    if d.get("未计入清单"):
        print("  WARN 未计入清单 %d 条（源表量/价有缺口，不得当 0）：%s"
              % (len(d["未计入清单"]), "；".join(
                  "%s %s(%s)" % (x["code"], x["name"], x["reason"])
                  for x in d["未计入清单"])))
    print("XML=%s size=%d schema=%s" % (fp, os.path.getsize(fp), "PASS" if ok else "FAIL"))
    print("汇总：A=%s M=%s O=%s I=%s 税金=%s 合计行=%s 文件总造价=%s"
          % (P5.m2(d["A"]), P5.m2(d["M"]), P5.m2(d["O"]), P5.m2(d["I"]),
             P5.m2(d["K"]), P5.m2(row_sum), P5.m2(total_file)))
    rows_detail = _fee_rows(d)
    lack = [r for r in rows_detail if r["source"] != "computed"]
    computed_amt = sum((C.D(r["金额"]) for r in rows_detail[:-1]
                        if r["source"] == "computed"), C.D(0))
    for r in rows_detail:
        print("  %-4s %-12s %14s  source=%s" % (
            r["费用代号"], r["名称"], r["金额"], r["source"]))
    print("  复算口径：%d/%d 行 computed，金额 %s / 下浮前 %s = %.2f%%"
          % (len(rows_detail) - len(lack), len(rows_detail), C.money(computed_amt),
             C.money(d["下浮前总造价"]),
             float(computed_amt / d["下浮前总造价"] * 100) if d["下浮前总造价"] else 0.0))
    if lack:
        print("  缺证清单（source≠computed，%d 项）：%s" % (
            len(lack), "；".join("%s(%s)" % (r["名称"], r["source"]) for r in lack)))
    dc = d.get("下浮") or {}
    with open(os.path.join(out_dir, "direct_export.json"), "w", encoding="utf-8") as f:
        json.dump({"rows": rows_detail, "缺证清单": lack,
                   "复算口径": {"computed_rows": len(rows_detail) - len(lack),
                             "total_rows": len(rows_detail),
                             "computed_amount": C.money(computed_amt),
                             "computed_pct": round(float(
                                 computed_amt / d["下浮前总造价"] * 100), 2)
                             if d["下浮前总造价"] else 0.0},
                   "源表总造价": P5.m2(d["source_total"]) if d["source_total"] is not None else None,
                   "下浮前总造价": P5.m2(d["下浮前总造价"]),
                   "下浮率": d.get("下浮率"),
                   "下浮后总造价": P5.m2(d["total"]) if d.get("下浮率") else None,
                   "下浮额": d.get("下浮额"),
                   "下浮": dc,
                   "下浮前源表差": (P5.m2(d["source_total"] - d["下浮前总造价"])
                              if d["source_total"] is not None else None),
                   "源表差": P5.m2(d["source_total"] - d["total"])
                   if d["source_total"] is not None else None,
                   "混口径检测": None,
                   "缺源清单": d.get("缺源清单", []),
                   "组成项有源": d.get("组成项有源", {}),
                   "汇总行": d.get("汇总行", {}),
                   "明细差异": d.get("明细差异", []),
                   "未计入清单": d.get("未计入清单", []),
                   "检测要素齐全": d.get("detect_ok"),
                   "导出警告": d.get("导出警告") or [],
                   "总造价状态": d.get("总造价状态"),
                   "源表总造价状态": d.get("源表总造价状态")}, f,
                  ensure_ascii=False, indent=1, default=str)
    if d.get("下浮率"):
        print("  DISCOUNT_APPLIED(%s) 下浮前=%s 下浮额=%s 下浮后=%s"
              % (d["下浮率"], P5.m2(d["下浮前总造价"]), d.get("下浮额"),
                 P5.m2(d["total"])))
        print("  DISCOUNT_BASIS_UNVERIFIED 下浮系数合同/招标依据未取得 → 依据待核实")
    elif "DISCOUNT_UNEXPLAINED" in (d.get("下浮flags") or []):
        print("  DISCOUNT_UNEXPLAINED 表-04 比下浮前少 %s，未登记下浮系数 → 待核实"
              % P5.m2(d["下浮前总造价"] - (d["source_total"] or 0)))
    if d["source_total"] is not None:
        print("SOURCE_总造价=%s 下浮后差=%s 下浮前差=%s"
              % (P5.m2(d["source_total"]), P5.m2(d["source_total"] - d["total"]),
                 P5.m2(d["source_total"] - d["下浮前总造价"])))
        print("  源表总造价状态=%s" % d.get("源表总造价状态"))
    print("  TOTAL_STATUS=%s" % d.get("总造价状态", "可用"))
    if errs:
        print("SCHEMA_ERRORS=%s" % json.dumps(errs, ensure_ascii=False))
    print("EXPORT_PROJECT_XML_RESULT=%s" % ("PASS" if good else "FAIL"))
    return 0 if good else 1


def read_summary(proj_dir):
    """从 project.db 的 project_summary 取 O/B/B1（组规：汇总金额只取汇总行）。

    返回 (summary, 是否有源)。无该表或无行 → 各项 0 + sources 标无源，且 has=False。
    """
    db = os.path.join(proj_dir, "project.db")
    summary = {"O": "0", "B": "0", "B1": "0", "other": [],
               "sources": {"其他项目": "无源", "单价措施": "无源", "单价措施人工额": "无源"}}
    if not os.path.exists(db):
        return summary, False
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    try:
        tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
        if "project_summary" not in tabs:
            return summary, False
        rows = [(str(r["label"] or ""), r["amount"]) for r in
                con.execute("select label,amount from project_summary order by id")]
    finally:
        con.close()
    if not rows:
        return summary, False

    def _pick(*needles):
        for lab, amt in rows:
            if all(n in lab for n in needles) and amt is not None:
                return str(amt), lab
        return None, None

    o, o_lab = _pick("其他项目")
    b, b_lab = _pick("单价措施")
    b1, b1_lab = _pick("单价措施", "人工")
    if o is not None:
        summary["O"] = o
        summary["sources"]["其他项目"] = "有源"
        summary["other"] = [(o_lab, o)]
    if b is not None:
        summary["B"] = b
        summary["sources"]["单价措施"] = "有源"
    if b1 is not None:
        summary["B1"] = b1
        summary["sources"]["单价措施人工额"] = "有源"
    return summary, True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    a = ap.parse_args()
    proj_row, db_items = load_db(a.dir)
    if not db_items:
        print("ERROR 项目无清单项，先 import-csv / import-boq-xlsx（不生成任何 XML）",
              file=sys.stderr)
        raise SystemExit(2)
    if (proj_row["boq_standard"] or "2013") != "2013":
        raise SystemExit("V3.5 只装 2013 口径；项目是 %s，2024 数据仅候选、待核实，不得导出"
                         % proj_row["boq_standard"])
    regime = "2013j" if (proj_row["tax_method"] or "").startswith("简易") else "2013"
    keys = proj_row.keys() if hasattr(proj_row, "keys") else []
    # 真实工程（审核/结算/2004 工程）一律走入口 B 直价：组价结构只是草稿，
    # 合成引擎 QUOTA 里没有真实定额编号，走入口 A 会 KeyError 而不是「缺源拒出」。
    if ("project_kind" in keys and proj_row["project_kind"] == "real"):
        priced = []
    else:
        priced = [i for i in db_items if i["subs"]]
    if not priced:
        # 入口 B「直价计费」：只有清单综合单价、无定额组价（审核稿主通道）
        con = sqlite3.connect(os.path.join(a.dir, "project.db"))
        con.row_factory = sqlite3.Row
        try:
            d = load_direct(con)
        finally:
            con.close()
        if d is None:
            print("ERROR 既无组价也无清单价，不导出 XML；先 add-quota 或 import-boq-xlsx",
                  file=sys.stderr)
            raise SystemExit(2)
        if d.get("缺源清单"):
            print("ERROR 缺源即拒出：" + "；".join(d["缺源清单"]) +
                  "；不出总造价、不导电子标书", file=sys.stderr)
            raise SystemExit(1)
        if d["M"] > 0 and not any("安全文明" in (m["name"] or "") for m in d["measures"]):
            print("ERROR 缺源即拒出：表-11 缺安全文明施工费行，不得在 XML 里填 0",
                  file=sys.stderr)
            raise SystemExit(1)
        if not d.get("detect_ok"):
            print("ERROR 缺混口径检测要素（表-04 总造价 / 表-13 税金基数），"
                  "不出「总造价」结论、不导电子标书：%s" % d.get("总造价状态"),
                  file=sys.stderr)
            raise SystemExit(1)
        return _export_direct(proj_row, d, os.path.join(a.dir, "out"))
    missing = [i["code"] for i in db_items if not i["subs"]]
    if missing:
        print("WARN 未组价清单（不导出，请先 add-quota）：%s" % ",".join(missing))
    rows, unpriced = engine_rows(priced, regime)
    if unpriced:
        # 有子目取不到定额消耗量：该清单金额会是"少了这几条"的数，不能当完整件导出。
        print("ERROR 缺源即拒出：以下子目库内无定额（不计价、不当 0）：%s"
              % "、".join(unpriced), file=sys.stderr)
        print("TOTAL_UNVERIFIED 缺源·不出数：电子标书不能少条目，不导出", file=sys.stderr)
        raise SystemExit(1)

    # 组规：总造价必须能追到 project_summary。无汇总行 → 缺源即拒出，绝不凭演示常量凑数。
    summary, has_src = read_summary(a.dir)
    if not has_src:
        print("ERROR 缺源即拒出：project.db 无 project_summary 汇总行，"
              "总造价无从追溯（不出总造价、不导电子标书）；"
              "本批只能作缺源试算件", file=sys.stderr)
        print("TOTAL_UNVERIFIED 缺源·不出数；O/B/B1 均未取到汇总行", file=sys.stderr)
        raise SystemExit(1)

    tag = "2017简易" if regime == "2013j" else "2017一般"
    root, meta = P5.build(tag, regime, items=rows, features={}, summary=summary)
    if root is None:
        # build() 已按契约判为「缺源·不出数」（总造价取不到）：不出件、不写假值。
        print("TOTAL_UNVERIFIED 缺源·不出数：总造价未取到（B1/其他项目/单价措施有缺项），"
              "不导电子标书", file=sys.stderr)
        raise SystemExit(1)
    # 项目信息覆盖
    bi = root.find(".//工程描述/基本信息")
    if bi is not None:
        bi.set("项目名称", proj_row["name"])
        bi.set("总说明", "由 project.db 导出（jxjia CLI / p5_from_project.py）")

    out_dir = os.path.join(a.dir, "out")
    os.makedirs(out_dir, exist_ok=True)
    fp = os.path.join(out_dir, "电子标书_V3.5.xml")
    etree.ElementTree(root).write(fp, encoding="utf-8", xml_declaration=True,
                                  pretty_print=True)

    schema = etree.XMLSchema(etree.parse(P5.XSD_V35))
    ok = schema.validate(etree.parse(fp))
    errs = [{"line": e.line, "message": e.message} for e in schema.error_log][:5]

    back = P5.xml_totals(root)
    eng = meta["engine"]
    checks = {
        "schema": ok,
        "汇总行 − 引擎总造价": P5.m2(C.D(back["subitem_sum"]) - C.D(eng["total"])),
        "清单子目数": back["items"],
    }
    print("PROJECT=%s items=%d regime=%s" % (proj_row["name"], len(rows), regime))
    print("XML=%s size=%d schema=%s" % (fp, os.path.getsize(fp),
                                        "PASS" if ok else "FAIL"))
    print("反算：A=%s C=%s 合计=%s 引擎=%s 差=%s"
          % (back["A"], back["C"], back["subitem_sum"], eng["total"],
             checks["汇总行 − 引擎总造价"]))
    if errs:
        print("SCHEMA_ERRORS=%s" % json.dumps(errs, ensure_ascii=False))
    good = ok and checks["汇总行 − 引擎总造价"] == "0.00"
    print("EXPORT_PROJECT_XML_RESULT=%s" % ("PASS" if good else "FAIL"))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
