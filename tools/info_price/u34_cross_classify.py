# -*- coding: utf-8 -*-
"""跨系统断言 v2：先把「无用量·不计」这类与匹配无关的状态摘掉，只留真分叉。
   A 与匹配无关：无用量·不计（工程不用此材料）
   B 匹配分叉：无同期信息价·待核实 / 本市无该档 / 归属不符·非景德镇口径
"""
import csv, os, sys, json
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"
books=json.load(open(r"D:\dsh\计价软件\out\reports\表05_全量.json",encoding="utf-8"))
NOSTATUS=defaultdict(Counter)
for b in books:
    for x in (b.get("行") or []):
        nm=str(x.get("材料") or x.get("名称") or x.get("name") or "").strip()
        s=str(x.get("status") or x.get("状态") or "")
        if nm and s: NOSTATUS[nm][s]+=1
def cat(s):
    if "无用量" in s: return "A_无用量·与匹配无关"
    if "无同期信息价" in s: return "B1_表05判无价·待核实"
    if "无该档" in s: return "B2_表05判本市无该档"
    if "归属不符" in s: return "B3_表05判非本市口径"
    if "可算" in s: return "OK"
    return "C_其他:"+s[:18]
hits=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"] in ("CITY","PROV") and str(r["keeps_R3"])=="1"]
hitrows=defaultdict(list)
for r in hits: hitrows[r["name"].strip()].append(r)
bycat=Counter(); rows_by=Counter(); detail=defaultdict(list)
for nm,cs in NOSTATUS.items():
    if nm not in hitrows: continue
    k=sorted({cat(s) for s in cs})
    bycat[tuple(k)]+=1; rows_by[tuple(k)]+=len(hitrows[nm])
    detail[tuple(k)].append((nm,len(hitrows[nm]),dict(cs)))
print("交集名称 %d 个，按状态分类："%sum(bycat.values()))
for k,c in bycat.most_common():
    print("   %-46s %2d 名称 ｜ %3d 行"%(" + ".join(k), c, rows_by[k]))
# 真分叉 = 含 B1/B2/B3 的
true=[k for k in bycat if any(x.startswith("B") for x in k)]
print("\n真分叉（表-05 判不可用 ∧ 覆盖率算命中）：%d 名称 / %d 行"%(
    sum(bycat[k] for k in true), sum(rows_by[k] for k in true)))
for k in true:
    for nm,c,cs in sorted(detail[k], key=lambda x:-x[1]):
        print("   %-30s 覆盖率 %2d 行 ｜ 表-05: %s"%(nm[:30],c,"/".join(sorted(cs))))
pure_A=[k for k in bycat if all(x.startswith("A") for x in k)]
print("\n纯「无用量·不计」误入交集的：%d 名称 / %d 行（应排除，非分叉）"%(
    sum(bycat[k] for k in pure_A), sum(rows_by[k] for k in pure_A)))
