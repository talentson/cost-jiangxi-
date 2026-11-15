# -*- coding: utf-8 -*-
"""验收：市政消耗量表抽样、合计、单位分布、库内表完整性。"""
import os, csv, sqlite3
from decimal import Decimal
from collections import Counter

ROOT = r"D:\dsh\计价软件"
OUT = os.path.join(ROOT, "out", "sjms修复")
DB = os.path.join(ROOT, "out", "gld_derived.sqlite")

pq = os.path.join(OUT, "sz2006_市政定额_汇总.csv")
pc = os.path.join(OUT, "sz2006_市政消耗量_正式表.csv")
q = list(csv.DictReader(open(pq, encoding="utf-8-sig")))
c = list(csv.DictReader(open(pc, encoding="utf-8-sig")))
print("定额行:", len(q), " 消耗行:", len(c))
print("消费行/定额 均值: %.2f" % (len(c) / len(q)))

print("")
print("== 抽样：多行定额前 3 条")
multi = [r for r in q if int(r["消耗行数"]) >= 3][:3]
for r in multi:
    rows = [x for x in c if x["文件"] == r["文件"] and x["定额编号"] == r["定额编号"]]
    print("  %s %s [%s] 基价=%s 行数=%s Σ=%s 差=%s %s" % (
        r["文件"], r["定额编号"], r["定额名称"], r["基价"], r["消耗行数"],
        r["Σ单价×数量"], r["差额"], r["闭环"]))
    for x in rows[:6]:
        print("      %-6s 单价=%-9s 数量=%-9s 金额=%s" % (
            x["消耗单位"], x["单价"], x["数量"], x["金额"]))

print("")
print("== 单位分布（消耗行）")
print("  ", dict(Counter(x["消耗单位"] for x in c).most_common(12)))

print("")
print("== 闭环不通过 TOP 原因（按差额绝对值）")
bad = sorted([r for r in q if r["闭环"] != "通过"],
             key=lambda r: abs(float(r["差额"] or 0)), reverse=True)[:5]
for r in bad:
    print("  %s %s %s 基价=%s Σ=%s 差=%s" % (
        r["文件"], r["定额编号"], r["定额名称"][:18], r["基价"], r["Σ单价×数量"], r["差额"]))

print("")
print("== 库内")
con = sqlite3.connect(DB)
cur = con.cursor()
for t in ("sjms_sz_quota", "sjms_sz_consumption"):
    print("  %-22s %d" % (t, cur.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]))
print("  gld_derived 表数:", cur.execute(
    "SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0])
print("  三费恒等抽验（基价=人工+材料+机械，前 5 条）:")
for code, base, lo, ma, mi in cur.execute(
        "SELECT code,base_price,labor,material,machine FROM sjms_sz_quota LIMIT 5"):
    s = (lo or 0) + (ma or 0) + (mi or 0)
    print("    %-8s 基价=%.2f 三费和=%.2f 差=%.2f" % (code, base, s, base - s))
con.close()
