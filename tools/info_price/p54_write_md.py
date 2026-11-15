# -*- coding: utf-8 -*-
"""出 p54 诊断 md；并给两份清单增列（线格单位 / 回图结论），不改原有判定。"""
import csv, json, os, sys
sys.stdout.reconfigure(encoding="utf-8")
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
g = json.load(open(os.path.join(GATE, "p54_几何.json"), encoding="utf-8"))
pitch, heights = g["pitch"], g["heights"]
tall = [h for h in heights if h > pitch * 1.3]
merged = g["merged_boundaries"]
rows = g["rows"]
unit_c = g["unit_col"][0] if g["unit_col"] else None

txt = ["# P5-a · p54 几何诊断（2026-11-12）", "",
       "## 一、行线几何（`_gate\\p54_几何.json`）", "",
       "| 项 | 值 |", "|---|---|",
       "| 横线段 | %d 条（去重后 y %d 个） |" % (g["hline_count"], len(g["hline_y"])),
       "| 竖线 x | %d 个 |" % len(g["vline_x"]),
       "| 主行距 | **%.1f pt** |" % pitch,
       "| 行高 >1.3×主行距 的行 | **%d 行**（%.1f / %.1f pt ≈ 2 行合并） |" % (len(tall), min(tall), max(tall)),
       "| 横线覆盖 <90% 的边界 | **%d 条**（覆盖 430.6 / 483.1 ≈ 89.1%） |" % len(merged),
       "| 单位列 | 列序 %s |" % unit_c, "",
       "## 二、用线格重跑 p54：那 6 行歧义消失", "",
       "网格行 r12–r17（BWFRP 接头）逐行取到：", "",
       "| 行 | 规格 | **单位（格内）** | 价格格（格内原文） |", "|---|---|---|---|"]
for r in rows:
    c = r["cells"]
    if not c or unit_c is None or len(c) <= unit_c:
        continue
    if c[unit_c].strip() != "个":
        continue
    prices = [x for x in c if any(ch.isdigit() for ch in x)]
    txt.append("| r%s | %s | **%s** | %s |" % (r["r"], (c[2] if len(c) > 2 else "")[:12],
                                               c[unit_c], prices[1] if len(prices) > 1 else ""))
txt += ["",
        "**结论**：单位列格内是 `个`，与库内 `unit='个'` 一致；**之前取到 `m` 是 OCR 锚点落进上一条「管材」行的格**，属方法缺陷，与库内数据无关。",
        "",
        "价格格实况：`13/8/6`、`18/8/8`、`30/14/14`、`38/18/18`、`47/21/22` —— 原图是**三种规格（管材/接头/管枕）价格并成一格**，"
        "属「**价格并格无法取单值**」，**不是漏读**。这类行 `price` 只能保持空并标 `PRICE_MERGED`，不得拆成三个价格。",
        "",
        "## 三、可复用判据（写进修复清单）", "",
        "> **若某页满足「行高 >1.3×主行距 的行数 ≥1」或「横线覆盖 <90% 的边界 ≥1 条」，该页行带必须按横线重建，禁止用 OCR 锚点定行。**",
        "> 合并跨度 N = round(异常行高 / 主行距)，N ≥ 2 即判跨行合并格；p54 的 N=2（33.5/18.7≈1.79）。",
        "",
        "推广到页级判据：`UNSAFE_LAYOUT = (tall_rows ≥ 1) or (partial_hlines ≥ 1)`；命中即走线格抽取（P5-b），不命中才允许 OCR 锚点法。"]
open(os.path.join(GATE, "P5-a_p54诊断.md"), "w", encoding="utf-8").write("\n".join(txt) + "\n")
print("-> _gate/P5-a_p54诊断.md｜主行距 %.1f｜异常行 %d｜部分横线 %d" % (pitch, len(tall), len(merged)))

# 增列：候选加「线格单位」（仅 p123 有），分歧加「回图结论」
p123 = {}
raw = os.path.join(GATE, "P5-b_p123线格抽取.csv")
if os.path.exists(raw):
    for r in csv.DictReader(open(raw, encoding="utf-8-sig")):
        p123.setdefault((r["名称"].strip(), r["规格"].strip()), r["单位"])
cp = os.path.join(GATE, "P5_2021-06_单位候选.csv")
cr = list(csv.DictReader(open(cp, encoding="utf-8-sig")))
for r in cr:
    r["线格单位"] = p123.get((r["名称"].strip(), r["规格"].strip()), "")
with open(cp, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(cr[0].keys())); w.writeheader(); w.writerows(cr)
print("候选表增列「线格单位」：%d 行，命中 %d" % (len(cr), sum(1 for r in cr if r["线格单位"])))

gp = os.path.join(GATE, "P5_单位分歧.csv")
gr = list(csv.DictReader(open(gp, encoding="utf-8-sig")))
for r in gr:
    if r["id"] in ("146183", "146184", "146185", "146186", "146187"):
        r["回图结论"] = "原图单位「个」；价格格为 13/8/6 类并格串 → 库内 unit 正确，带内取词错"
with open(gp, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(gr[0].keys())); w.writeheader(); w.writerows(gr)
print("分歧表增列「回图结论」：%d 行，已填 %d" % (len(gr), sum(1 for r in gr if r["回图结论"] != "未回图")))
