# -*- coding: utf-8 -*-
"""跨系统断言 v3：按桶拆。表-05 是景德镇单城口径 -> 只与 CITY 桶可比；PROV 桶单列（口径不同，不判红）。"""
import csv, os, sys, json
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"
books=json.load(open(r"D:\dsh\计价软件\out\reports\表05_全量.json",encoding="utf-8"))
NS=defaultdict(Counter)
for b in books:
    for x in (b.get("行") or []):
        nm=str(x.get("材料") or x.get("名称") or x.get("name") or "").strip(); s=str(x.get("status") or x.get("状态") or "")
        if nm and s: NS[nm][s]+=1
def bad(s): return "无用量" not in s and "可算" not in s   # 与匹配有关的不可用
unusable={nm for nm,cs in NS.items() if any(bad(s) for s in cs)}
print("表-05 与匹配有关的不可用材料：%d 个名称"%len(unusable))
hits=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"] in ("CITY","PROV") and str(r["keeps_R3"])=="1"]
for scope in ("CITY","PROV"):
    sub=[r for r in hits if r["hit_scope"]==scope]
    inter=defaultdict(int)
    for r in sub:
        if r["name"].strip() in unusable: inter[r["name"].strip()]+=1
    print("\n%s 桶 %d 行：与表-05 不可用材料求交 -> %d 名称 / %d 行"%(
        scope,len(sub),len(inter),sum(inter.values())))
    for nm,c in sorted(inter.items(), key=lambda x:-x[1])[:12]:
        print("   %-28s %2d 行 ｜ 表-05: %s"%(nm[:28],c,"/".join(sorted(NS[nm]))[:34]))
    print("   断言 %s"%("PASS" if not inter else "FAIL"))
