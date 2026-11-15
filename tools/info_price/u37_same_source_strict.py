# -*- coding: utf-8 -*-
"""严格同源判定 + 跨系统断言（分桶、分方向）。
   同源定义：分解件与表-05 的 mtime 都晚于池库(info_price.sqlite) 与池映射(pool_level_map_v4.csv) 的 mtime，
   且两者间隔 <= 30 分钟（同一次池状态）。否则 SKIP。"""
import csv, os, sys, json, hashlib, time
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
DEC=os.path.join(B,r"out\信息价\_gate\覆盖率v3_逐行分解.csv")
T05=os.path.join(B,r"out\reports\表05_全量.json")
DB=os.path.join(B,r"out\信息价\info_price.sqlite")
POOL=os.path.join(B,r"out\信息价\pool_level_map_v4.csv")
def meta(p):
    st=os.stat(p)
    h=hashlib.sha256(open(p,"rb").read(1<<20)).hexdigest()[:8].upper()
    return dict(p=os.path.basename(p), mtime=st.st_mtime,
                ts=time.strftime("%m-%d %H:%M:%S", time.localtime(st.st_mtime)),
                sha8=h, kb=round(st.st_size/1024,1))
m={k:meta(v) for k,v in (("分解件",DEC),("表-05",T05),("池库",DB),("池映射",POOL))}
for k,v in m.items():
    print("%-6s %s  %s  %8.1f KB"%(k,v["sha8"],v["ts"],v["kb"]))
nrows=sum(1 for _ in open(DEC,encoding="utf-8-sig"))-1
print("分解件行数 %d"%nrows)
pool_t=max(m["池库"]["mtime"],m["池映射"]["mtime"])
gap=abs(m["分解件"]["mtime"]-m["表-05"]["mtime"])
same = m["分解件"]["mtime"]>=pool_t and m["表-05"]["mtime"]>=pool_t and gap<=1800
print("\n同源判定：池状态 %s ｜ 两侧间隔 %.0f 分钟 -> %s"%(
    time.strftime("%m-%d %H:%M:%S", time.localtime(pool_t)), gap/60, "同源" if same else "不同源"))
if not same:
    print("SKIP：不同源，不做断言"); sys.exit(0)
books=json.load(open(T05,encoding="utf-8"))
NS=defaultdict(Counter)
for bk in books:
    for x in (bk.get("行") or []):
        nm=str(x.get("材料") or x.get("名称") or x.get("name") or "").strip()
        s=str(x.get("status") or x.get("状态") or "")
        if nm and s: NS[nm][s]+=1
def direction(states):
    if all("无用量" in s for s in states): return "A_与匹配无关(无用量)"
    if any("无同期信息价" in s for s in states): return "B1_表05判库里无价"
    if any("无该档" in s for s in states): return "B2_表05判本市无该档"
    if any("归属不符" in s for s in states): return "B3_表05判非本市口径"
    return "C_其他"
rows=[r for r in csv.DictReader(open(DEC,encoding="utf-8-sig")) if str(r["keeps_R3"])=="1"]
tot=Counter()
for scope in ("CITY","PROV"):
    sub=[r for r in rows if r["hit_scope"]==scope]
    inter=defaultdict(int)
    for r in sub:
        nm=r["name"].strip()
        if nm in NS and direction(NS[nm]).startswith(("B","C")): inter[nm]+=1
    print("\n%s 桶 %d 行 -> 真分叉 %d 名称 / %d 行  断言=FAIL(红)"%(scope,len(sub),len(inter),sum(inter.values())))
    dd=Counter()
    for nm,c in inter.items():
        d=direction(NS[nm]); dd[d]+=c
    for d,c in dd.most_common(): print("   %-26s %3d 行"%(d,c))
    tot[scope]=sum(inter.values())
    for nm,c in sorted(inter.items(), key=lambda x:-x[1])[:6]:
        print("      %-24s %2d 行 ｜ %s"%(nm[:24],c,"/".join(sorted(NS[nm]))[:30]))
print("\n合计真分叉 %d 行 = CITY %d + PROV %d"%(tot["CITY"]+tot["PROV"],tot["CITY"],tot["PROV"]))
