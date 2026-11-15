# -*- coding: utf-8 -*-
"""① 265 行逐行二选一（Chief：不许整桶豁免）：
   宽错该剔 —— 库内命中行 spec 为空，而池材料名尾部带规格（碎石 10／镀锌铁丝 φ0.7／C15），
               等于拿无档价顶有档需求，性质同立缘石 = 档位未校验；
   结构差可机检 —— 库内命中行 spec 非空，且与池档归一后能对上（含剥离规格后）。
"""
import csv, os, re, sys, sqlite3
sys.path.insert(0, os.path.join(r"D:\dsh\计价软件","tools","engine"))
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
DB=os.path.join(B,r"out\信息价\info_price.sqlite")
THREE=os.path.join(B,r"out\信息价\_gate\分叉三列_别名兜底过宽.csv")
sys.path.insert(0, os.path.join(B,"tools","engine"))
import info_price as M
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
rows=[r for r in csv.DictReader(open(THREE,encoding="utf-8-sig")) if r["列"].startswith("①")]
print("① 列 %d 行"%len(rows))
SPEC_IN_NAME=re.compile(r"(C\d{2,3}|φ\s*\d+(?:\.\d+)?|Φ\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:mm|mm以内)?\s*$)")
def tail_spec(nm):
    m=SPEC_IN_NAME.search(nm or "")
    return m.group(1) if m else ""
out=[]; cnt=Counter()
for r in rows:
    iid=(r["info_id"] or "").strip()
    q=con.execute("select ifnull(spec,''),ifnull(unit,''),price,name from info_price where id=?",(int(iid),)).fetchone() if iid.isdigit() else None
    isp=(q[0] if q else "").strip(); iname=(q[3] if q else "")
    ts=tail_spec(r["表05材料名"])
    # 判：库 spec 空 且 名字带规格 -> 宽错
    if not isp and ts:
        k="宽错该剔·库无档却顶有档"; note="库 %s 无 spec，池名带档 %r"%(iname, ts)
    elif not isp and not ts:
        k="宽错该剔·两侧都无档但有偏差"; note="库 %s 无 spec，池名无档" % iname
    else:
        # 库有档：再比档值，池名尾档必须能在库 spec 里对上，否则仍是档位不符
        digs=re.findall(r"\d+(?:\.\d+)?", ts) if ts else []
        ok = bool(digs) and any(d in isp for d in digs) if digs else False
        if not ts:
            k="结构差可机检·池无档库有档"; note="库 spec=%r（需判断是否属综合档）" % isp
        elif ok:
            k="结构差可机检·档相符"; note="尾档 %r ⊂ 库 spec %r" % (ts, isp)
        else:
            k="宽错该剔·档值不符"; note="尾档 %r 对不上库 spec %r" % (ts, isp)
    cnt[k]+=1
    out.append(dict(列=k,工程=r["工程"],桶=r["桶"],表05材料名=r["表05材料名"],覆盖率命中名=r["覆盖率命中名"],
                    库内名=iname,库内spec=isp,池名尾档=ts,说明=note))
print("\n二选一：")
for k,v in cnt.most_common(): print("   %-32s %3d 行"%(k,v))
print("\n明细（前 12）：")
for o in out[:12]:
    print("   %-24s %-16s 库spec=%-14r 尾档=%-8r %s"%(o["表05材料名"][:24],o["覆盖率命中名"][:16],o["库内spec"],o["池名尾档"],o["列"][:12]))
p=os.path.join(B,r"out\信息价\_gate\①265_宽错与结构差_逐行.csv")
with open(p,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
print("\n-> %s"%p)
