# -*- coding: utf-8 -*-
"""我的④ vs 数据侧 v2 清单，逐行对齐，输出差异组。"""
import csv, hashlib, io, collections, os
POOL=r"D:\dsh\计价软件\out\信息价\pool_level_map_v3.csv"
V2=r"D:\dsh\计价软件\out\信息价\_gate\短名假匹配_清单_v2.csv"
rows=list(csv.DictReader(io.StringIO(open(POOL,"rb").read().decode("utf-8-sig"))))
UTIL_WORD={"电","水","天然气","煤气"}; UTIL_OK={"自来水","水费","电费","施工用水","生活用水","商业用水","天然气","煤气","民用电","工业用电","柴油","汽油"}
SPEC=["综合","中粗","中砂","细砂","粗砂","细","粗","大","小","国产","进口","一级","二级","三级","合格","优等","普通","特级","甲级","乙级","白色","黑色","本色","含税","不含税","地区","价格","参考价","同径"]
STRIP="0123456789#＃Φφ×xX*.· _/\\()（）[]【】:：,，、'\"“”‘’-"
SIZE=["mm","cm","kg","t","L","ML","毫升","厘米","毫米","m³","m3"]
def spec_tail(t):
    for ch in STRIP: t=t.replace(ch," ")
    for w in SIZE: t=t.replace(w," ")
    for w in SPEC: t=t.replace(w," ")
    return t.strip()==""
mine=set(); grp=collections.Counter()
for r in rows:
    n=(r.get("name") or "").strip(); i=(r.get("info_name") or "").strip()
    if not i or len(i)>2: continue
    if n==i: k="①"
    elif i in UTIL_WORD and n in UTIL_OK: k="②"
    elif n.startswith(i) and spec_tail(n[len(i):]): k="③"
    else: k="④"
    if k=="④": mine.add((r.get("member_code"),n,i))
theirs=set()
for r in csv.DictReader(io.StringIO(open(V2,"rb").read().decode("utf-8-sig"))):
    theirs.add((r.get("member_code"),(r.get("name") or "").strip(),(r.get("info_name") or "").strip()))
print("mine④=%d  theirs_v2=%d" % (len(mine),len(theirs)))
only_mine=mine-theirs; only_theirs=theirs-mine
print("仅我=%d  仅他=%d  交集=%d" % (len(only_mine),len(only_theirs),len(mine&theirs)))
print("\n--- 仅我判④（他判③/②）前 40 组 ---")
c=collections.Counter((n,i) for _,n,i in only_mine)
for (n,i),k in c.most_common(40): print(f"  {k:>3}  {n}  ←  {i}")
print("\n--- 仅他判④（我判③）前 40 组 ---")
c2=collections.Counter((n,i) for _,n,i in only_theirs)
for (n,i),k in c2.most_common(40): print(f"  {k:>3}  {n}  ←  {i}")
