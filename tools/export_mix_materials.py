# -*- coding: utf-8 -*-
"""导出明文层可得的「配比式材料清单」（只有编码/名称，无组成/无单价）。"""
import os, re, csv, sqlite3, collections

OD = r"D:\dsh\计价软件\out"
c = sqlite3.connect(os.path.join(OD, "gld.sqlite"))
PAT = re.compile(r"\d+\s*[:：]\s*\d+")
rows = []
for book, code, name in c.execute("SELECT book, code, name FROM material"):
    if PAT.search(name or ""):
        rows.append({"分册": book, "材料编码": code, "名称": name,
                     "类型": "配比式（名称含配比号）", "单位": "", "组成": "待核实（加密层）",
                     "单价": "待核实（加密层）"})
c.close()

op = os.path.join(OD, "配比材料清单.csv")
with open(op, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["分册", "材料编码", "名称", "类型", "单位", "组成", "单价"])
    w.writeheader()
    for r in rows:
        w.writerow(r)
print("写出 %s（%d 行）" % (op, len(rows)))
cnt = collections.Counter(r["分册"] for r in rows)
print("")
print("| 分册 | 配比式材料条数 |")
print("|---|---|")
for b, n in cnt.most_common(12):
    print("| %s | %d |" % (b[:30], n))
print("")
print("样例 8 条：")
for r in rows[:8]:
    print("   %-12s %s" % (r["材料编码"], r["名称"][:40]))
