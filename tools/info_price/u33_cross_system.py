# -*- coding: utf-8 -*-
"""跨系统一致性断言：表-05 判「非可算（待核实/未匹配/无该档）」的材料，覆盖率不得计为命中。
   交集非空即红；逐行打印交集材料，看分叉是否只 SMA 一处。"""
import csv, os, sys, json
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"
T05=r"D:\dsh\计价软件\out\reports\表05_全量.json"
books=json.load(open(T05,encoding="utf-8"))
print("表-05 本数 %d"%len(books))
first=books[0]
lr=first.get("行") or []
print("本行条目 %d；行字段：%s"%(len(lr), list(lr[0].keys()) if lr else "无"))
if lr: print("样例：", json.dumps(lr[0],ensure_ascii=False)[:420])
# status 值域
st=Counter()
for b in books:
    for x in (b.get("行") or []):
        st[str(x.get("status") or x.get("状态") or "")]+=1
print("\nstatus 值域（13 本）：", dict(st.most_common(12)))
ok_keys=[k for k in ("status","状态","match","匹配") if lr and k in lr[0]]
print("用于判定的键：", ok_keys)
KEY=ok_keys[0] if ok_keys else "status"
NAMEKEY=[k for k in ("材料","名称","name","材料名","材料名称") if lr and k in lr[0]]
print("名称键：", NAMEKEY)
NK=NAMEKEY[0] if NAMEKEY else "name"
SPECKEY=[k for k in ("规格","spec","池规格") if lr and k in lr[0]]
SK=SPECKEY[0] if SPECKEY else None
print("规格键：", SK)
nonok=defaultdict(set)
for b in books:
    for x in (b.get("行") or []):
        s=str(x.get(KEY) or "")
        if s and "可算" not in s:
            nonok[str(x.get(NK) or "").strip()].add(s[:24])
print("\n表-05 非可算材料 %d 个名称"%len(nonok))
hits=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"] in ("CITY","PROV") and str(r["keeps_R3"])=="1"]
hitname=Counter(r["name"].strip() for r in hits)
inter={k:v for k,v in nonok.items() if k in hitname}
print("覆盖率命中材料 %d 个名称 / %d 行"%(len(hitname),len(hits)))
print("\n交集（表-05 非可算 ∧ 覆盖率算命中）%d 个名称："%len(inter))
tot=0
for k,v in sorted(inter.items(), key=lambda x:-hitname[x[0]]):
    tot+=hitname[k]
    print("   %-22s 表-05 判 %-26s 覆盖率命中 %d 行"%(k[:22], "/".join(sorted(v))[:26], hitname[k]))
print("   交集行数合计 %d"%tot)
print("\n断言：%s"%("PASS 交集为空" if not inter else "FAIL 交集 %d 名称 / %d 行"%(len(inter),tot)))
