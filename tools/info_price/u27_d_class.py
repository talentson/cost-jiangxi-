# -*- coding: utf-8 -*-
"""D 类（池有档 × 信息有档）档值比较：先出配对形状，再定判据。只读探查。"""
import csv, os, re, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"; DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"] in ("CITY","PROV") and str(r["keeps_R3"])=="1"]
D=[r for r in rows if (r["spec"] or "").strip()]
print("D 类（池 spec 非空）%d 行"%len(D))
info={}
for r in D:
    iid=(r["info_id"] or "").strip()
    if iid.isdigit() and int(iid) not in info:
        q=con.execute("select id,name,ifnull(spec,''),ifnull(unit,''),price,city,level from info_price where id=?",(int(iid),)).fetchone()
        info[int(iid)]=q
pairs=Counter()
for r in D:
    iid=(r["info_id"] or "").strip()
    q=info.get(int(iid)) if iid.isdigit() else None
    pairs[(r["name"].strip(), r["spec"].strip(), (q[1] if q else ""), (q[2] if q else ""), r["unit"])]+=1
print("不同（池名,池规格,信息名,信息规格,单位）组合 %d 组，前 25："%len(pairs))
for k,c in pairs.most_common(25):
    print("  %-16s | 池档=%-22s -> %-20s | 信息档=%-16s | %s ×%d"%(k[0][:16],k[1][:22],k[2][:20],k[3][:16],k[4],c))
# 规格是否可比：有无数字
def nums(s):
    return re.findall(r"\d+(?:\.\d+)?", s or "")
nonum=[k for k in pairs if not nums(k[1])]
print("\n池 spec 里不含数字的组：%d 组 / %d 行"%(len(nonum), sum(pairs[k] for k in nonum)))
for k in nonum[:10]: print("   ",k, pairs[k])
