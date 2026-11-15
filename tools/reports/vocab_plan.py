# -*- coding: utf-8 -*-
"""首批词表补充清单：13 本未匹配里出现本数最多的条目，每条给「补什么 + 预期减多少未匹配行」。

输入：out\\reports\\表05_未匹配材料_13本汇总.csv（已带原因/nearest/差异点）
输出：out\\reports\\首批词表补充清单.md + .csv
"""
import csv
import io
import os
from collections import Counter

WS = r"D:\dsh\计价软件"
AGG = os.path.join(WS, "out", "reports", "表05_未匹配材料_13本汇总.csv")
OUT_MD = os.path.join(WS, "out", "reports", "首批词表补充清单.md")
OUT_CSV = os.path.join(WS, "out", "reports", "首批词表补充清单.csv")

# 点名条目（Chief 2026-11-11 指出的四条中最容易补的一批）
NAMED = ("钢筋 HRB400以内φ12～18", "生石灰", "水泥 32.5", "吸水砖")


def 补什么(r):
    why = r["原因"]
    near = (r["nearest"] or "").strip()
    spec = (r["nearest_spec"] or "").strip()
    diff = (r["差异点"] or "")
    if why == "品目不同":
        if near:
            return "族别名：把本项并入「%s」族（或建同族别名对）" % near
        return "新建族（信息价无对应实体）"
    if why == "规格档不符":
        return "规格档映射：本项档位 ↔ 信息价「%s」档" % (spec or near or "?")
    if why == "单位需换算":
        return "换算规则：%s（同量纲固定系数）" % diff
    if why == "信息价确无此项":
        if "PG道路嵌缝胶" in str(r.get("名称")):
            return "信息价确无此项·**需外部询价（询价单留档）**——无价源不能造价，不写「新增族」"
        if "沥青混凝土" in str(r.get("名称")):
            return ("先核信息价计量单位（t 还是 m³）→ 再定族/规格档；"
                    "白改黑主材，跨量纲到时才发现会返工")
        if "跨量纲" in diff:
            return "采集另一计量口径报价，或建「块↔m²」规格换算（需规格尺寸）"
        return "新增族 + 价格来源（询价单/合同价/信息价新增栏目）"
    if why == "沥青族排除":
        return "等数据侧清标（单位 t/m³、型号 AC-13C/AC-20C、税口径三样齐）后才可用"
    if why == "非材料项":
        return "不补（定额综合项，已从分母剔除）"
    return "人工核对后归类"


def main():
    rows = list(csv.DictReader(io.open(AGG, encoding="utf-8-sig")))
    rows = [r for r in rows if r["原因"] != "非材料项"]
    rows.sort(key=lambda r: (-int(r["出现本数"]),
                             -float(r["总用量"] or 0)))
    picked = [r for r in rows if int(r["出现本数"]) >= 10]
    have = {r["名称"] for r in picked}
    for name in NAMED:                      # 点名条目即使已降到 <10 本也列出来
        if name in have:
            continue
        hit = next((r for r in rows if r["名称"].startswith(name[:6])), None)
        if hit:
            picked.append(hit)
    L = ["# 首批词表补充清单（atthesaurus v3 输入）", "",
         "来源：`out\\reports\\表05_未匹配材料_13本汇总.csv`（13 本、六类归因、带候选）。",
         "口径：出现本数 ≥10 的条目 + 你点名的四条（钢筋/生石灰/水泥 32.5/吸水砖）。",
         "「预期减未匹配行」按每本 1 行计（= 出现本数），供排序优先级用。", "",
         "| # | 名称 | 规格 | 单位 | 出现本数 | 总用量 | 归因 | nearest（候选） | 补什么 | 预期减未匹配行 |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    total = 0
    out = []
    for i, r in enumerate(picked, 1):
        n = int(r["出现本数"])
        total += n
        plan = 补什么(r)
        L.append("| %d | %s | %s | %s | %d | %s | %s | %s | %s | %d |" % (
            i, r["名称"], r["规格"] or "", r["单位"], n, r["总用量"], r["原因"],
            (r["nearest"] or "") + (("/" + r["nearest_spec"]) if r["nearest_spec"] else ""),
            plan, n))
        out.append({**r, "补什么": plan, "预期减未匹配行": n})
    dist = Counter(r["原因"] for r in picked)
    L += ["", "**本批 %d 条，预计减少未匹配 %d 行次**；归因分布：%s。" % (
        len(picked), total, "、".join("%s %d" % (k, v) for k, v in dist.items())), "",
          "> 顺序建议：先「族别名/规格档映射」（改词表即可，不动库），再「换算规则」，"
          "最后才是「新增族 + 采集价格」（要外部来源）。", "",
          "> 沥青族（原材料）不在本清单：清标前一律排除，补词表也解决不了错配风险。"]
    io.open(OUT_MD, "w", encoding="utf-8").write("\n".join(L) + "\n")
    with io.open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["名称", "规格", "单位", "出现本数", "总用量", "原因",
                    "nearest", "nearest_spec", "nearest_unit", "差异点", "补什么",
                    "预期减未匹配行"])
        for r in out:
            w.writerow([r["名称"], r["规格"], r["单位"], r["出现本数"], r["总用量"],
                        r["原因"], r["nearest"], r["nearest_spec"], r["nearest_unit"],
                        r["差异点"], r["补什么"], r["预期减未匹配行"]])
    print("THESAURUS=%s" % OUT_MD)
    print("条目=%d 预计减未匹配=%d 行次" % (len(picked), total))
    for r in out:
        print("  %-18s %-4s %2d本 %-14s %-8s %s" % (
            r["名称"][:18], r["单位"], int(r["出现本数"]), r["总用量"][:14],
            r["原因"], r["补什么"][:40]))


if __name__ == "__main__":
    main()
