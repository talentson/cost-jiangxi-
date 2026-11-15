# -*- coding: utf-8 -*-
"""⑴ 引用关系分「同期/跨期」；⑵ 7,065 伪行按误取来源六类占比 + 规格列污染检查。
输出：_gate/引用关系_同期vs跨期.csv、_gate/伪行六类占比.md
"""
import csv, os, re, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
GATE = os.path.join(WS, "out", "信息价", "_gate")
RE_Q = re.compile(r"(\d{4})年第(\d{1,2})期")
DN = {15, 20, 25, 32, 40, 50, 65, 80, 100, 125, 150, 200, 250, 300, 350, 400, 500, 600, 700, 800}
THK = {1.0, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 14, 16, 18, 20}


def period_of(issue):
    m = RE_Q.search(issue or "")
    return "%s-%02d" % (m.group(1), int(m.group(2))) if m else ""


# ---- ⑴ 同期 vs 跨期
rows = list(csv.DictReader(open(os.path.join(GATE, "引用关系.csv"), encoding="utf-8-sig")))
same = cross = 0
other = 0
out = []
for r in rows:
    p = period_of(r["期次"])
    ref = "%s-%s" % (r["ref_year"], r["ref_month"]) if r["ref_year"] and r["ref_month"] else ""
    if not ref:
        kind = "无法解析"
        other += 1
    elif ref == p:
        kind = "同期"
        same += 1
    else:
        kind = "跨期"
        cross += 1
    out.append(dict(期次=r["期次"], 页码=r["页码"], 本期period=p, ref_period=ref,
                    ref_city=r["ref_city"], ref_table=r["ref_table"], 类别=kind, ref_note=r["ref_note"]))
p1 = os.path.join(GATE, "引用关系_同期vs跨期.csv")
with open(p1, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
print("⑴ 引用关系 %d 条：同期 %d、跨期 %d、无法解析 %d" % (len(rows), same, cross, other))
print("   同期占比 %.1f%% → %s" % (100.0 * same / len(rows), "可做回填" if same > cross else "跨期为主，回填器不做"))
print("-> ", p1)

# ---- ⑵ 六类占比
pr = list(csv.DictReader(open(os.path.join(GATE, "伪行剔除清单.csv"), encoding="utf-8-sig")))
cat = Counter()
for r in pr:
    try:
        v = float(r["误取数字"])
    except ValueError:
        cat["其他"] += 1
        continue
    if 1990 <= v <= 2100 and float(v).is_integer():
        cat["年份"] += 1
    elif 1 <= v <= 12 and float(v).is_integer():
        cat["月份/小整数"] += 1
    elif v in DN:
        cat["管径(DN)"] += 1
    elif v in THK:
        cat["壁厚(mm)"] += 1
    elif float(v).is_integer() and len(str(int(v))) >= 3:
        cat["型号数字/其他大整数"] += 1
    else:
        cat["其他"] += 1
tot = sum(cat.values())
lines = ["# 伪行 7,065 条按误取来源分类", "", "| 类别 | 条数 | 占比 |", "|---|---|---|"]
for k, v in cat.most_common():
    lines.append("| %s | %d | %.1f%% |" % (k, v, 100.0 * v / tot))
lines.append("| **合计** | **%d** | 100%% |" % tot)
big = cat["型号数字/其他大整数"] + cat["管径(DN)"]
lines += ["", "「型号数字 + 管径」合计 **%d（%.1f%%）** → %s"
          % (big, 100.0 * big / tot, ">30%，建议对横版做全量结构自检" if big > 0.3 * tot else "≤30%，先按六类逐项修")]
open(os.path.join(GATE, "伪行六类占比.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n".join(lines))
