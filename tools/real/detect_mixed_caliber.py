# -*- coding: utf-8 -*-
"""引擎侧独立复核：表-04「总造价/税基 = 1.03005」= 1.09（税金）× 0.945（下浮 5.5%）。

2026-11-10 更正：此前判为「模板混口径/少计」是错误定性。现按「下浮后口径」复核：
  税基 = 表-13 税金基数（或 A+M+I）；下浮前 = 税基×1.09；下浮后 = 表-04 工程总造价；
  下浮额 = 税基×0.05995；判据走 out\\real\\下浮率登记.json：
    - 有登记且 下浮后 ≈ 税基×1.09×0.945 → 判定「下浮后金额（系数 0.945）」，状态「待核实（依据）」
    - 无登记但比值≈1.03005 → DISCOUNT_UNEXPLAINED（不得定性为计算错误）
产物：out\\real\\engine_下浮0945_独立复核.csv / .json、v3_total_registry.json、
      13本v3总造价_待核实清单.md
复现：python tools\\real\\detect_mixed_caliber.py
"""
import csv
import glob
import importlib.util
import json
import os
import sys

ENGINE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine")
sys.path.insert(0, ENGINE)
import discount_registry  # noqa: E402

WS = r"D:\dsh\计价软件"
BASE = os.path.join(WS, "samples", "白改黑", "高新区航空小镇基础设施一期工程（结算审核）")
OUT = os.path.join(WS, "out", "real")
TOL = 0.03
K9 = 1.09
K945 = 0.945
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def load_bx():
    spec = importlib.util.spec_from_file_location(
        "boq_xlsx", os.path.join(WS, "tools", "engine", "boq_xlsx.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def pick(rows, label):
    for r in rows:
        if r["name"] == label:
            return r["amount"]
    return None


def main():
    bx = load_bx()
    files = sorted(glob.glob(os.path.join(BASE, "**", "*.xlsx"), recursive=True))
    files = [f for f in files
             if os.path.splitext(os.path.basename(f))[0] == os.path.basename(os.path.dirname(f))
             and os.path.splitext(os.path.basename(f))[0] != "白改黑道路及梧桐大道附属"]
    results = []
    for f in files:
        road = os.path.splitext(os.path.basename(f))[0]
        try:
            r = bx.parse(f)
        except Exception as e:
            results.append({"路": road, "文件": f, "错误": "%s: %s" % (type(e).__name__, e)})
            continue
        s04 = r["aux"]["summary04"]
        fees = {x["name"]: x for x in r["aux"]["fees"]}
        A = pick(s04, "分部分项工程量清单计价合计")
        M = pick(s04, "措施项目合计") or pick(s04, "总价措施项目清单计价合计")
        I = pick(s04, "规费")
        total = pick(s04, "工程总造价")
        tax = fees.get("税金") or {}
        base = tax.get("base")
        rate = tax.get("rate")
        tax_amt = tax.get("amount")
        row = {"路": road, "A": A, "M": M, "I": I,
               "税基_表13": base, "税率": rate, "税金": tax_amt, "表04_总造价": total,
               "文件": f}
        if total is None or base is None:
            row["判定"] = "字段缺失"
            results.append(row)
            continue
        calc_base = (A + M + I) if None not in (A, M, I) else None
        row["税基_A+M+I"] = calc_base
        row["税金核对"] = (abs(tax_amt - base * rate / 100) <= TOL) if tax_amt is not None else None
        row["税金核对"] = row["税金核对"]
        row["总造价/税基"] = round(total / base, 7)
        before = round(base * K9, 2)
        after = total
        disc_amt = round(before - after, 2)
        row["下浮前_税基x109"] = before
        row["下浮额"] = disc_amt
        entry = discount_registry.lookup(name="白改黑-" + road, road=road)
        factor = float(entry["factor"]) if entry and entry.get("factor") else None
        row["下浮登记"] = entry.get("id") if entry else None
        if factor is not None and abs(after - before * factor) <= TOL:
            row["判定"] = "下浮后金额（系数 %s）" % entry["factor"]
            row["面积差"] = round(after - before * factor, 2)
            row["依据状态"] = "合同/招标依据未取得 → 待核实"
        elif tax_amt is not None and abs(total - (base + tax_amt)) <= TOL:
            row["判定"] = "内平"
        elif abs(row["总造价/税基"] - 1.03005) <= 0.0001:
            row["判定"] = "DISCOUNT_UNEXPLAINED（比值=1.09×0.945，未登记下浮系数）"
            row["依据状态"] = "未登记"
        else:
            row["判定"] = "其他不平"
        results.append(row)

    os.makedirs(OUT, exist_ok=True)
    fp = os.path.join(OUT, "engine_下浮0945_独立复核.csv")
    cols = ["路", "A", "M", "I", "税基_表13", "税率", "税金", "表04_总造价",
            "下浮前_税基x109", "下浮额", "下浮登记", "面积差", "税基_A+M+I",
            "税金核对", "总造价/税基", "判定", "依据状态", "文件", "错误"]
    with open(fp, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in results:
            w.writerow(r)
    jp = os.path.join(OUT, "engine_下浮0945_独立复核.json")
    with open(jp, "w", encoding="utf-8") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=1, default=str)

    explained = [r for r in results if r.get("判定", "").startswith("下浮后金额")]
    unexplained = [r for r in results if r.get("判定", "").startswith("DISCOUNT_UNEXPLAINED")]
    # 统一登记：13 本 v3 总造价 = 下浮后金额；依据待核实
    reg = []
    for r in results:
        v3 = r.get("表04_总造价")
        is_disc = r.get("判定", "").startswith("下浮后金额")
        reg.append({"路": r.get("路"), "v3总造价": v3, "下浮前": r.get("下浮前_税基x109"),
                    "下浮率": "0.945" if is_disc else None, "下浮额": r.get("下浮额"),
                    "税基": r.get("税基_表13"), "总造价/税基": r.get("总造价/税基"),
                    "下浮后差": r.get("面积差"), "判定": r.get("判定"),
                    "状态": ("待核实（下浮后金额；下浮系数 0.945 依据待核实）" if is_disc
                           else ("可用" if r.get("判定") == "内平" else "待核实"))})
    v3_sum = round(sum((x["v3总造价"] or 0) for x in reg), 2)
    before_sum = round(sum((x["下浮前"] or 0) for x in reg), 2)
    base_sum = round(sum((x["税基"] or 0) for x in reg), 2)
    recalc_sum = round(sum(round((x["税基"] or 0) * K9, 2) for x in reg), 2)
    disc_sum = round(before_sum - v3_sum, 2)
    registry = {
        "本数": len(reg),
        "下浮后金额本数": len(explained),
        "未登记下浮本数": len(unexplained),
        "v3总造价合计": v3_sum,
        "下浮前合计": before_sum,
        "税基合计": base_sum,
        "按9%重算合计": recalc_sum,
        "下浮额合计": disc_sum,
        "差额合计": round(v3_sum - recalc_sum, 2),
        "口径": ("2026-11-10 更正：1.03005 = 1.09×0.945（下浮 5.5%），不是混口径；"
                 "v3总造价为下浮后金额，下浮系数合同/招标依据未取得 → 依据待核实，"
                 "不得当确定值展示，也不得认定下浮合法/不当"),
        "更正": "撤销「模板混口径/少计 6,607,803.49」定性；该金额为下浮额",
        "rows": reg}
    rp = os.path.join(OUT, "v3_total_registry.json")
    with open(rp, "w", encoding="utf-8") as fh:
        json.dump(registry, fh, ensure_ascii=False, indent=1)

    mp = os.path.join(OUT, "13本v3总造价_待核实清单.md")
    lines = [
        "# 13 本审核书 v3 总造价登记（下浮后金额；下浮系数依据待核实）", "",
        "> 来源：`tools\\real\\detect_mixed_caliber.py` 引擎独立解析 13 本审核书 表-04／表-13。",
        "> **2026-11-10 更正**：`总造价/税基 = 1.03005 = 1.09（税金）× 0.945（下浮 5.5%）`，"
        "不是混口径、不是少计税；6,607,803.49 是下浮额。",
        "> 状态：**下浮后金额已逐本闭合；下浮系数 0.945 的合同/招标依据未取得 → 依据待核实**。",
        "> 任何界面/报告不得当确定值展示，也不得认定下浮合法或不当。",
        "",
        "| 路 | v3 总造价（下浮后） | 下浮前（税基×1.09） | 下浮额 | 税基（表-13） | 总造价/税基 | 状态 |",
        "|---|---|---|---|---|---|---|"]
    for x in reg:
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            x["路"], x["v3总造价"], x["下浮前"], x["下浮额"], x["税基"],
            x["总造价/税基"], x["状态"]))
    lines += ["", "| 合计 | **%s** | **%s** | **%s** | **%s** | — | 全部依据待核实 |" % (
        v3_sum, before_sum, disc_sum, base_sum),
        "", "下浮系数：**0.945（下浮 5.50%%）**；下浮前合计 **%s** − 下浮额 **%s** = 下浮后合计 **%s**。" % (
            before_sum, disc_sum, v3_sum),
        "依据状态：合同/招标文件未取得；取到前只陈述「已按下浮 5.5% 计算」，不作合法/不当认定。"
        "（登记：`out\\real\\下浮率登记.json`）"]
    with open(mp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print("本数=%d 下浮后金额=%d 未登记=%d 内平=%d 其他=%d" % (
        len(results), len(explained), len(unexplained),
        len([r for r in results if r.get("判定") == "内平"]),
        len([r for r in results if r.get("判定") in ("其他不平", "字段缺失")])))
    for r in results:
        print("  %-12s 判定=%-34s 总造价/税基=%-10s 下浮前=%-14s 下浮后=%-14s 状态=%s" % (
            r.get("路"), r.get("判定"), r.get("总造价/税基"),
            r.get("下浮前_税基x109"), r.get("表04_总造价"),
            "待核实（依据）" if r.get("判定", "").startswith("下浮后金额") else "-"))
    print("v3总造价(下浮后)合计=%s 下浮前合计=%s 下浮额合计=%s 按9%%重算=%s"
          % (v3_sum, before_sum, disc_sum, recalc_sum))
    print("CSV=%s\nJSON=%s\nREGISTRY=%s\nMD=%s" % (fp, jp, rp, mp))
    return 0 if len(results) >= 13 and len(explained) == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
