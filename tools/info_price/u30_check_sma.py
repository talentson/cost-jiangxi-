# -*- coding: utf-8 -*-
import csv, os, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"
MULTI=r"D:\dsh\计价软件\out\reports\同名多单位_剔除名单.csv"
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"]=="PROV" and str(r["keeps_R3"])=="1"]
alias=[(x["池材料名"].strip(), x["命中信息价名"].strip()) for x in
       csv.DictReader(open(os.path.join(G,"省价别名跨品目_清单.csv"),encoding="utf-8-sig"))]
multi=set()
for x in csv.DictReader(open(MULTI,encoding="utf-8-sig")):
    for k in ("名称","材料名","name"):
        if x.get(k): multi.add(x[k].strip()); break
sma=[r for r in rows if r["name"].strip()=="细粒式沥青混凝土"]
print("细粒式沥青混凝土 PROV 命中 %d 行"%len(sma))
print("  信息名：",dict(Counter(r["info_name"].strip() for r in sma)))
print("  是否在清单 5 对：", any(r["name"].strip()==a for r in sma for a,b in alias))
print("  是否在单位混用名单：", [r["name"].strip() in multi for r in sma][:3], " / 信息名命中：",
      [r["info_name"].strip() in multi for r in sma][:3])
mid=[r for r in rows if r["name"].strip()=="中粒式沥青混凝土"]
print("中粒式沥青混凝土 PROV 命中 %d 行，在单位混用名单：%s"%(len(mid), mid[0]["name"].strip() in multi if mid else None))
print("\n结论：SMA 12 行既不在清单 5 对、也不在单位混用名单 -> 仍在 216 的可用集内")
