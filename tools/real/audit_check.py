# -*- coding: utf-8 -*-
"""审核书机检——单命令批量检查器（缺源 / 总造价口径 / 取费依据）。

用法：
    python tools\\real\\audit_check.py <xlsx文件或目录> [更多...] [--out 输出目录]

输出：每个审核书一本检查单（Markdown + JSON），并在终端打印汇总表。
退出码：0=全部通过；1=有发现项（缺陷/待核实）；2=用法或读取错误。

两道模板均由 `template_adapter` 识别，不再写死单一模板：
  t04  「结算审核」版  表-04/08/11/12/13（单位工程，单值）
  fei1 「审核书」版    【费1】单位工程审核对比表（送审/审定/增减三值）
  summary 汇总级       【单项1】/【项1】/表-03/表-02 —— 跳过

三道检查口径（2026-11-10 修订）：
  C1 缺源：一~七 汇总行是否齐全、金额是否可读；规费/措施明细是否存在。
           缺任一 → FAIL。读不到即缺源，绝不填 0。
  C2 总造价口径：税基 = 一+二+三+四+五；
           先判 E 是否 = 税基×(1+税率)（未下浮）；
           再拿 E 去匹配 `out\\real\\下浮率登记.json` 已登记的下浮系数
           （如 0.945 → 1.09×0.945=1.03005）；
           命中登记系数 → DISCOUNT_APPLIED（系数已证实，依据状态另给，不算缺陷）；
           两者都不成立 → DISCOUNT_UNEXPLAINED，才是真异常。
           **任何人不得再用「比值≠税率」直接判混口径**——2026-11-10 已因此误判 660 万。
  C3 取费依据：措施顶层项、规费明细项的「计算基数/费率」填充率；
           无基数无费率 = 不可复算，统计不可复算金额及其占表列总造价比例。
           fei1 模板的费率写在「计算表达式」里（如 `*12.32%`），按表达式取，不按列取。
"""
import argparse
import glob
import json
import os
import sys
from decimal import Decimal, InvalidOperation

import template_adapter as ta

try:                                     # 量价交叉验证（G6）；缺模块时降级为「不适用」而不断言通过
    import price_stats as ps
except ImportError:                      # pragma: no cover
    ps = None

try:                                     # 清单异常规则（G3）
    import anomaly_rules as ar
except ImportError:                      # pragma: no cover
    ar = None

try:                                     # 疑似漏项基线（G5），批量层用
    import scope_check as ps_scope
except ImportError:                      # pragma: no cover
    ps_scope = None

Q = Decimal("0.01")

try:
    from openpyxl import load_workbook
except ImportError:
    print("需要 openpyxl：用 D:\\工作\\audit\\.venv\\Scripts\\python.exe 运行", file=sys.stderr)
    raise SystemExit(2)

NAMES = ta.NAMES


def num(v):
    return ta.num(v)


def q(x):
    return ta.q(x)


def _blank_result(name, status, reason):
    return {"文件": name, "状态": status, "原因": reason, "检查": {}}


def _c2_block(base, rate, total, verdict):
    return {
        "命中": not ta.is_discount_explained(verdict),
        "判定": verdict["status"],
        "税基": str(base) if base is not None else None,
        "税率": str(rate) if rate is not None else None,
        "表列总造价": str(total) if total is not None else None,
        "下浮系数": str(verdict["factor"]) if verdict.get("factor") is not None else None,
        "按口径应交": str(verdict.get("expected")) if verdict.get("expected") is not None else None,
        "差额": str(verdict.get("diff")) if verdict.get("diff") is not None else None,
        "依据状态": "已证实" if verdict.get("basis_verified") else "待核实",
        "说明": verdict.get("note"),
        "E除税基": round(float(total / base), 7) if (base and total is not None) else None,
    }


def check_t04(path, wb, registry):
    s04, s11, s13 = ta._sheet(wb, "表-04"), ta._sheet(wb, "表-11"), ta._sheet(wb, "表-13")
    if s04 is None:
        return None
    t04, present = ta.read_t04(s04)
    items11, total11 = ta.read_t11(s11) if s11 is not None else ([], None)
    fee13, total13, tax = ta.read_t13(s13) if s13 is not None else ([], None, {})

    A, B, C, O, I = (t04.get("一"), t04.get("二"), t04.get("三"), t04.get("四"), t04.get("五"))
    K, E = t04.get("六"), t04.get("七")
    base = sum((x for x in (A, B, C, O, I) if x is not None), Decimal(0)) if A is not None else None
    rate = tax.get("费率")
    tax_calc = (base * rate / Decimal(100)).quantize(Q) if (base is not None and rate is not None) else None
    verdict = ta.judge_discount(base, rate, E, registry)

    # C1
    missing = [f"{k} {NAMES[k]}" for k in NAMES if not present.get(k)]
    no_detail11 = s11 is None or not items11
    no_detail13 = s13 is None or total13 is None
    c1_ok = not missing and not no_detail11 and not no_detail13

    # C3
    def has_basis(it):
        return bool(it.get("基数")) or (it.get("费率") is not None)

    rows11 = [it for it in items11 if it.get("金额") is not None]
    m11, m11_ok = len(rows11), sum(1 for it in rows11 if has_basis(it))
    m13, m13_ok = len(fee13), sum(1 for it in fee13 if it.get("费率") is not None)
    amount11 = C if C is not None else (total11 if total11 is not None else None)
    amount13 = I if I is not None else (total13 if total13 is not None else None)
    unver = Decimal(0)
    if m11 and m11_ok == 0 and amount11 is not None:
        unver += amount11
    if m13 and m13_ok == 0 and amount13 is not None:
        unver += amount13
    unver_pct = float(unver / E * 100) if E else None

    findings = []
    if missing:
        findings.append("缺源：汇总行缺失 " + "；".join(missing))
    if no_detail11:
        findings.append("缺源：表-11 无措施明细")
    if no_detail13:
        findings.append("缺源：表-13 无规费明细")
    if verdict["status"] == "DISCOUNT_UNEXPLAINED":
        findings.append("总造价口径无法解释：%s" % verdict["note"])
    if verdict["status"] == "DISCOUNT_APPLIED":
        findings.append("已按下浮系数 %s 计算（%s）；**下浮依据待核实**，不得认定合法或不当"
                        % (verdict["factor"], verdict.get("note", "")))
    if tax_calc is not None and K is not None and abs(tax_calc - K) > Decimal("0.01"):
        findings.append("税金行与税基×税率不符：表内 %s，重算 %s" % (K, tax_calc))
    if s11 is not None and m11 and m11_ok == 0:
        findings.append("取费依据：表-11 %d 行有金额者全部无基数/费率（金额按表-04 三，%s）" % (m11, amount11))
    if s13 is not None and m13 and m13_ok == 0:
        findings.append("取费依据：表-13 %d 个规费项全部无费率" % m13)

    return {
        "文件": os.path.basename(path),
        "模板": "t04",
        "模板说明": "结算审核版（表-04/08/11/12/13）",
        "状态": "有发现" if findings else "通过",
        "检查": {
            "C1_缺源": {"通过": c1_ok, "缺失汇总行": missing,
                        "表11明细": not no_detail11, "表13明细": not no_detail13},
            "C2_混口径": _c2_block(base, rate, E, verdict),
            "C3_取费依据": {"表11顶层项": m11, "表11有基数或费率": m11_ok,
                            "表13规费项": m13, "表13有费率": m13_ok,
                            "不可复算金额": str(unver),
                            "占表列总造价_pct": round(unver_pct, 2) if unver_pct is not None else None},
        },
        "发现": findings,
    }


def check_fei1(path, wb, registry):
    ws = ta._sheet(wb, "费1")
    if ws is None:
        return None
    sums, present, fee_rows = ta.read_fei1(ws)
    lump = ta.fei1_lump_sum_items(ws)

    def pick(key, pref="审定"):
        d = sums.get(key) or {}
        v = d.get(pref)
        if v is None:
            v = d.get("送审")
        return v

    parts = {k: pick(k) for k in ("一", "二", "三", "四", "五")}
    base = None
    if parts["一"] is not None:
        base = sum((v for v in parts.values() if v is not None), Decimal(0))
    K, E = pick("六"), pick("七")
    rate = None
    if K is not None and base:
        try:
            rate = ta.q(K / base * Decimal(100))
        except (InvalidOperation, ArithmeticError):
            rate = None
    if rate is None:
        rate = ta.expr_rate((sums.get("六") or {}).get("审定表达式") or
                            (sums.get("六") or {}).get("送审表达式"))
    verdict = ta.judge_discount(base, rate, E, registry)

    missing = [f"{k} {NAMES[k]}" for k in NAMES if not present.get(k)]
    no_detail13 = not fee_rows
    c1_ok = not missing and not no_detail13

    m11 = len([it for it in lump if it.get("金额") is not None])
    m11_ok = len([it for it in lump if it.get("金额") is not None and ta.expr_has_rate(it.get("表达式"))])
    m13 = len(fee_rows)
    m13_ok = len([r for r in fee_rows if ta.expr_has_rate(r.get("审定表达式") or r.get("送审表达式"))])
    amount11 = parts["三"]
    amount13 = parts["五"]
    unver = Decimal(0)
    if m11 and m11_ok == 0 and amount11 is not None:
        unver += amount11
    if m13 and m13_ok == 0 and amount13 is not None:
        unver += amount13
    unver_pct = float(unver / E * 100) if E else None

    findings = []
    if missing:
        findings.append("缺源：汇总项缺失 " + "；".join(missing))
    if no_detail13:
        findings.append("缺源：【费1】无规费明细行")
    if verdict["status"] == "DISCOUNT_UNEXPLAINED":
        findings.append("总造价口径无法解释：%s" % verdict["note"])
    if verdict["status"] == "DISCOUNT_APPLIED":
        findings.append("已按下浮系数 %s 计算（%s）；下浮依据待核实" % (verdict["factor"], verdict.get("note", "")))
    if m11 and m11_ok == 0:
        findings.append("取费依据：总价措施 %d 个顶层项无费率（金额 %s）" % (m11, amount11))
    if m13 and m13_ok == 0:
        findings.append("取费依据：规费 %d 项均无费率" % m13)

    return {
        "文件": os.path.basename(path),
        "模板": "fei1",
        "模板说明": "审核书版（【费1】单位工程审核对比表，送审/审定双值）",
        "状态": "有发现" if findings else "通过",
        "检查": {
            "C1_缺源": {"通过": c1_ok, "缺失汇总行": missing,
                        "表11明细": bool(lump), "表13明细": not no_detail13},
            "C2_混口径": _c2_block(base, rate, E, verdict),
            "C3_取费依据": {"表11顶层项": m11, "表11有基数或费率": m11_ok,
                            "表13规费项": m13, "表13有费率": m13_ok,
                            "不可复算金额": str(unver),
                            "占表列总造价_pct": round(unver_pct, 2) if unver_pct is not None else None},
            "双值": {k: {"送审": str(sums[k].get("送审")), "审定": str(sums[k].get("审定")),
                         "增减": str(sums[k].get("增减"))} for k in sums},
        },
        "发现": findings,
    }


def _load_boq_xlsx():
    import importlib.util
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "engine", "boq_xlsx.py")
    spec = importlib.util.spec_from_file_location("boq_xlsx", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _boq_rows(path, workbook=None):
    """一次解析出分部分项清单行，供 C4/C5 共用（避免同一文件解析三遍）。"""
    try:
        bx = _load_boq_xlsx()
        r = bx.parse(path, workbook)
    except Exception as e:  # noqa: BLE001
        return None, "清单解析失败：%r" % (e,)
    rows = [x for x in r["boq"] if x.get("kind") == "清单-分部分项"]
    if not rows:
        return None, "无分部分项清单行（汇总级或模板不含表-08）"
    # G10 源定位：每条命中都要能回到「文件!工作表!行号」，否则进不了审计底稿
    fname = os.path.basename(path)
    for x in rows:
        x["源"] = "%s!%s!%s" % (fname, x.get("sheet") or "?", x.get("row") or "?")
    return rows, None


def c4_price_check(rows):
    """C4 量价合理性：同类项单价离散、大金额集中度、离群项、量价显性异常。"""
    if ps is None:
        return {"适用": False, "原因": "price_stats 模块缺失"}
    if rows is None:
        return {"适用": False, "原因": "无分部分项清单行"}
    a = ps.analyze(rows)
    conc = a["concentration"]
    return {"适用": True, "行数": a["rows"], "合计": a["total"],
            "前20%项占比": conc["top_n_ratio"], "TOPN项数": conc["top_n"],
            "TOP20项占比": conc["top20_ratio"],
            "最大单项占比": conc["max_item_ratio"], "最大单项": conc["max_item"],
            "CV组数": len(a["cv_groups"]),
            "CV超标组": sum(1 for g in a["cv_groups"] if g["flag"]),
            "离群项": len(a["outliers"]),
            "疑似": a["flags"]}


def c5_anomaly_check(rows, summary_names=None, caliber=None, measure_names=None):
    """C5 清单异常：编码/特征/单位/合价四项可机检规则；判不了的规则写「不适用」不写「通过」。"""
    if ar is None:
        return {"适用": False, "原因": "anomaly_rules 模块缺失"}
    if rows is None:
        return {"适用": False, "原因": "无分部分项清单行"}
    a = ar.analyze(rows, summary_names, caliber, measure_names)
    return {"适用": True, "行数": len(rows),
            "A01_空编码": a["A01_编码"]["空编码"],
            "A01_位数异常": len(a["A01_编码"]["位数异常"]),
            "A01_重复编码": len(a["A01_编码"]["重复编码"]),
            "A02_特征为空": a["A02_特征"]["特征为空"],
            "A02_缺必查字段": a["A02_特征"]["缺必查字段数"],
            "A02_特征完整率_pct": a["A02_特征"].get("完整率"),
            "A02_按字段汇总": a["A02_特征"].get("按字段汇总"),
            "A03_单位不匹配": a["A03_单位"]["命中数"],
            "A04_合价不符": a["A04_合价"]["命中数"],
            "A04_换算行数": a["A04_合价"].get("换算行数", 0),
            "A07_口径": a["A07_口径"],
            "A11_漏项": a.get("A11_漏项"),
            "未覆盖规则": a["未覆盖规则"],
            "疑似": a["疑似"]}


def _attach_c45(path, res, workbook=None, summary_names=None, caliber=None, measure_names=None):
    """一次解析、两条检查（C4 量价 + C5 清单异常）。"""
    if not res or not res.get("检查"):
        return res
    rows, why = _boq_rows(path, workbook)
    c4 = c4_price_check(rows)
    c5 = c5_anomaly_check(rows, summary_names, caliber, measure_names)
    if rows is None:
        c4 = {"适用": False, "原因": why}
        c5 = {"适用": False, "原因": why}
    res["检查"]["C4_量价"] = c4
    res["检查"]["C5_清单异常"] = c5
    for tag, blk in (("量价疑似", c4), ("清单异常疑似", c5)):
        if blk.get("适用"):
            for f in blk["疑似"]:
                res["发现"].append("%s：%s" % (tag, f))
    if res["发现"]:
        res["状态"] = "有发现"
    return res


def _attach_c4(path, res, workbook=None):
    if not res or not res.get("检查"):
        return res
    c4 = c4_price_check(path, workbook)
    res["检查"]["C4_量价"] = c4
    if c4.get("适用"):
        for f in c4["疑似"]:
            res["发现"].append("量价疑似：%s" % f)
        if res["发现"]:
            res["状态"] = "有发现"
    return res


def _summary_names(wb, key):
    """取汇总表的一~七 行名，供 A07（2024 仍单列规费）判定用。"""
    try:
        ws = ta._sheet(wb, key)
        if ws is None:
            return []
        names = []
        for row in ws.iter_rows(values_only=True):
            cells = [("" if v is None else str(v).strip()) for v in row]
            if len(cells) > 1 and cells[0] in NAMES:
                names.append(cells[1])
            elif len(cells) > 1 and cells[0] == "五" and "规费" in (cells[1] or ""):
                names.append(cells[1])
        return names
    except Exception:  # noqa: BLE001
        return []


def _measure_names(wb, key):
    """取措施表顶层项名称，供 G7 判「安全文明施工费」是否已更名「安全生产措施费」。"""
    try:
        if key == "表-11":
            ws = ta._sheet(wb, "表-11")
            if ws is None:
                return []
            items, _ = ta.read_t11(ws)
            return [str(i.get("名称") or "") for i in items]
        ws = ta._sheet(wb, "费1")
        if ws is None:
            return []
        return [str(i.get("名称") or "") for i in ta.fei1_lump_sum_items(ws)]
    except Exception:  # noqa: BLE001
        return []


def check_one(path, registry=None, caliber=None):
    registry = registry if registry is not None else ta.load_discount_registry()
    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        tpl, desc = ta.detect(wb)
        if tpl == "t04":
            r = check_t04(path, wb, registry) or _blank_result(
                os.path.basename(path), "无法解析", "识别为 t04 但找不到表-04")
            r = _attach_c45(path, r, wb, _summary_names(wb, "表-04"), caliber, _measure_names(wb, "表-11"))
            return r
        if tpl == "fei1":
            r = check_fei1(path, wb, registry) or _blank_result(
                os.path.basename(path), "无法解析", "识别为 fei1 但读不到一~七")
            return _attach_c45(path, r, wb, _summary_names(wb, "费1"), caliber, _measure_names(wb, "费1"))
        if tpl == "summary":
            return _blank_result(os.path.basename(path), "跳过", desc)
        return _blank_result(os.path.basename(path), "无法解析", desc)
    finally:
        wb.close()


def render_md(res):
    L = ["# 审核书机检单 — %s" % res["文件"], ""]
    L.append("- 结论：**%s**" % res["状态"])
    if res.get("模板说明"):
        L.append("- 模板：%s" % res["模板说明"])
    if res.get("原因"):
        L.append("- 原因：%s" % res["原因"])
        return "\n".join(L)
    c = res["检查"]
    L += ["", "| 检查项 | 结果 | 要点 |", "|---|---|---|"]
    c1 = c["C1_缺源"]
    L.append("| C1 缺源 | %s | 汇总行缺 %d 项；措施明细 %s；规费明细 %s |"
             % ("PASS" if c1["通过"] else "FAIL", len(c1["缺失汇总行"]),
                "有" if c1["表11明细"] else "无", "有" if c1["表13明细"] else "无"))
    c2 = c["C2_混口径"]
    c2_label = {"NO_DISCOUNT": "PASS", "DISCOUNT_APPLIED": "下浮(已登记)",
                "DISCOUNT_UNEXPLAINED": "命中", "INSUFFICIENT": "要素不全"}.get(c2["判定"], c2["判定"])
    L.append("| C2 总造价口径 | %s | 税基 %s，税率 %s%%，表列 %s，E/税基 %s；系数 %s，差额 %s |"
             % (c2_label, c2["税基"], c2["税率"], c2["表列总造价"], c2["E除税基"],
                c2["下浮系数"] or "-", c2["差额"]))
    if c2["判定"] == "DISCOUNT_APPLIED":
        L.append("| ↳ 依据状态 | **待核实** | %s |" % c2["说明"])
    c3 = c["C3_取费依据"]
    c3_label = "不可复算" if ((c3["表11顶层项"] and c3["表11有基数或费率"] == 0) or
                            (c3["表13规费项"] and c3["表13有费率"] == 0)) else "PASS"
    L.append("| C3 取费依据 | %s | 措施 %d/%d 有基数或费率；规费 %d/%d 有费率；不可复算 %s（%s%%） |"
             % (c3_label, c3["表11有基数或费率"], c3["表11顶层项"],
                c3["表13有费率"], c3["表13规费项"], c3["不可复算金额"], c3["占表列总造价_pct"]))
    c4 = c.get("C4_量价") or {}
    if c4.get("适用"):
        L.append("| C4 量价 | %s | 行 %s，合计 %s；前20%% 项（%s 项）占比 %s，TOP20 占比 %s，最大单项 %s；"
                 "CV 超标 %s/%s 组，离群 %s 项 |"
                 % ("疑似 %d" % len(c4["疑似"]) if c4["疑似"] else "PASS",
                    c4["行数"], c4["合计"], c4["TOPN项数"], c4["前20%项占比"], c4["TOP20项占比"],
                    c4["最大单项占比"], c4["CV超标组"], c4["CV组数"], c4["离群项"]))
    else:
        L.append("| C4 量价 | 不适用 | %s |" % c4.get("原因", "-"))
    c5 = c.get("C5_清单异常") or {}
    if c5.get("适用"):
        L.append("| C5 清单异常 | %s | 空编码 %s、位数异常 %s、重复编码 %s；特征为空 %s、缺必查字段 %s（完整率 %s%%）；"
                 "单位不匹配 %s；合价不符 %s；A07 %s |"
                 % ("疑似 %d" % len(c5["疑似"]) if c5["疑似"] else "PASS",
                    c5["A01_空编码"], c5["A01_位数异常"], c5["A01_重复编码"],
                    c5["A02_特征为空"], c5["A02_缺必查字段"], c5.get("A02_特征完整率_pct"),
                    c5["A03_单位不匹配"],
                    "%s（其中换算行 %s 已按系数还原、不判错）" % (
                        c5["A04_合价不符"], c5.get("A04_换算行数", 0)),
                    ("命中" if c5["A07_口径"].get("命中") else
                     "未执行·缺口径" if not c5["A07_口径"].get("执行") else "PASS")))
        if c5.get("未覆盖规则"):
            L.append("| ↳ 未覆盖规则 | 不适用 | %s |" % "；".join(
                "%s：%s" % (k, v) for k, v in c5["未覆盖规则"].items()))
    else:
        L.append("| C5 清单异常 | 不适用 | %s |" % c5.get("原因", "-"))
    if res["发现"]:
        L += ["", "## 发现项"]
        L += ["- %s" % f for f in res["发现"]]
    L += ["", "> 本检查单只做机检，不构成审计定性。C2 命中「下浮系数」不等于下浮合法——"
              "系数的合同/招标依据须另取；C2 只有在 DISCOUNT_UNEXPLAINED 时才是金额异常。"]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="审核书机检：缺源 / 总造价口径 / 取费依据")
    ap.add_argument("paths", nargs="+", help="审核书 xlsx 文件或目录")
    ap.add_argument("--out", default=None, help="检查单输出目录（默认 out\\audit_check）")
    ap.add_argument("--caliber", choices=["2013", "2024"], default=None,
                    help="计价口径，供 A07（2024 仍单列规费）判定；不传则本条『未执行·缺口径』")
    a = ap.parse_args()
    caliber = a.caliber

    files = []
    for p in a.paths:
        if os.path.isdir(p):
            files.extend(sorted(glob.glob(os.path.join(p, "**", "*.xlsx"), recursive=True)))
        elif os.path.isfile(p):
            files.append(p)
        else:
            print("路径不存在：%s" % p, file=sys.stderr)
            return 2
    files = [f for f in files if not os.path.basename(f).startswith("~$")]
    if not files:
        print("未找到 xlsx", file=sys.stderr)
        return 2

    out = a.out or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "out", "audit_check")
    os.makedirs(out, exist_ok=True)

    registry = ta.load_discount_registry()
    if not registry["exists"]:
        print("警告：未找到下浮率登记 %s，C2 一律按未登记处理" % registry["path"], file=sys.stderr)

    results = []
    for f in files:
        try:
            results.append(check_one(f, registry, caliber))
        except Exception as e:  # noqa: BLE001
            results.append(_blank_result(os.path.basename(f), "读取失败", repr(e)))

    bad = 0
    print("%-26s %-6s %-10s %-6s %-12s %s" % ("审核书", "模板", "结论", "缺源", "总造价口径", "取费依据"))
    for r in results:
        if r["状态"] in ("跳过", "无法解析", "读取失败"):
            if r["状态"] != "跳过":
                bad += 1
            print("%-26s %-6s %-10s %s" % (r["文件"][:26], r.get("模板") or "-", r["状态"], r.get("原因", "")))
            continue
        c = r["检查"]
        if r["状态"] == "有发现":
            bad += 1
        c2 = c["C2_混口径"]
        c2s = {"NO_DISCOUNT": "PASS", "DISCOUNT_APPLIED": "下浮%s" % c2["下浮系数"],
               "DISCOUNT_UNEXPLAINED": "命中", "INSUFFICIENT": "要素不全"}.get(c2["判定"], c2["判定"])
        print("%-26s %-6s %-10s %-6s %-12s %s" % (
            r["文件"][:26], r["模板"], r["状态"],
            "PASS" if c["C1_缺源"]["通过"] else "FAIL", c2s,
            "不可复算" if ((c["C3_取费依据"]["表11顶层项"] and c["C3_取费依据"]["表11有基数或费率"] == 0)
                         or (c["C3_取费依据"]["表13规费项"] and c["C3_取费依据"]["表13有费率"] == 0)) else "PASS"))

    base = os.path.join(out, "check_%s" % __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(base, exist_ok=True)
    for r in results:
        stem = (r.get("模板") or "x") + "_" + os.path.splitext(os.path.basename(r["文件"]))[0][:38]
        with open(os.path.join(base, stem + ".md"), "w", encoding="utf-8") as fh:
            fh.write(render_md(r))
    with open(os.path.join(base, "_summary.json"), "w", encoding="utf-8") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(base, "_汇总.md"), "w", encoding="utf-8") as fh:
        fh.write("# 审核书机检汇总\n\n共 %d 本，有发现/失败 %d 本。\n\n" % (len(results), bad))
        for r in results:
            fh.write("- %s（%s）：%s\n" % (r["文件"], r.get("模板") or "-", r["状态"]))
        # A11 同类工程基线法：需要整批数据，逐本判不了，在这里统一做
        book_cats = {}
        for r in results:
            c5 = (r.get("检查") or {}).get("C5_清单异常") or {}
            a11 = (c5.get("A11_漏项") or {}) if isinstance(c5, dict) else {}
            if a11.get("执行") and a11.get("构件类"):
                book_cats[r["文件"]] = set(a11["构件类"])
        if ps_scope is not None and len(book_cats) >= ps_scope.MIN_BOOKS_FOR_BASELINE:
            freq = {}
            for s in book_cats.values():
                for c in s:
                    freq[c] = freq.get(c, 0) + 1
            baseline = sorted(c for c, n in freq.items()
                             if n / len(book_cats) >= ps_scope.BASELINE_MIN_RATIO)
            fh.write("\n## 疑似漏项·同类工程基线法\n\n")
            fh.write("- 样本 %d 本；基线构件类（≥%.0f%% 本出现）：%s\n\n"
                     % (len(book_cats), ps_scope.BASELINE_MIN_RATIO * 100, "、".join(baseline)))
            any_miss = False
            for b, s in sorted(book_cats.items()):
                lack = [c for c in baseline if c not in s]
                if lack:
                    any_miss = True
                    fh.write("- **%s** 缺：%s（疑似，需补图纸/招标范围核实；也可能含在综合单价或分包内）\n"
                             % (b, "、".join(lack)))
            if not any_miss:
                fh.write("- 无：各本均覆盖全部基线构件类\n")
    print("\n检查单输出：%s" % base)
    print("RESULT=%s 共%d本 有发现或失败%d本" % ("PASS" if bad == 0 else "FINDINGS", len(results), bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
