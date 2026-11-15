# -*- coding: utf-8 -*-
"""② 列终版台账：列名按测试建议改为「已命中被闸拦下 + 闸名」，逐条带 reason 原文与处置。"""
import csv, os, sys, json
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
books=json.load(open(B+r"\out\reports\表05_全量.json",encoding="utf-8"))
TARGET={"中砂":"体积口径","抗裂贴":"体积口径","石屑":"归属不符","镀锌铁丝(综合)":"档位不可比",
        "镀锌铁丝 φ0.7":"档位不可比","镀锌铁丝 φ1.2～2.2":"档位不可比"}
seen=defaultdict(lambda: {"n":0,"reason":"","status":"","books":set()})
for bk in books:
    pj=str(bk.get("工程") or "").strip()
    for x in (bk.get("行") or []):
        nm=str(x.get("name") or "").strip()
        if nm in TARGET:
            d=seen[nm]; d["n"]+=1; d["books"].add(pj)
            d["reason"]=d["reason"] or str(x.get("reason") or "")[:160]
            d["status"]=d["status"] or str(x.get("status") or "")
rows=[]
for nm,d in sorted(seen.items(), key=lambda x:-x[1]["n"]):
    gate=TARGET[nm]
    disp={"体积口径":"保留现状·判据正确（基期价差>3倍，先判松实方/含运）",
          "归属不符":"关闭·三方都对（p77 章节「市政材料」无城市名，city=全省 正确）",
          "档位不可比":"措辞待改·status 写「无同期信息价」应改为「档位不可比」+来源行"}[gate]
    rows.append(dict(列="已命中被闸拦下",闸名=gate,材料=nm,表05行数=d["n"],
                     涉及本数=len(d["books"]),表05状态=d["status"],reason原文=d["reason"],处置=disp))
p=os.path.join(B,r"out\信息价\_gate\②列_已命中被闸拦下_台账.csv")
with open(p,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print("② 列终版台账（列名已改为「已命中被闸拦下」）：")
for r in rows:
    print("   %-16s %-8s %2d 行/%2d 本 ｜ %s"%(r["材料"][:16],r["闸名"],r["表05行数"],r["涉及本数"],r["处置"][:28]))
print("\n合计 %d 行"%sum(r["表05行数"] for r in rows))
print("-> %s"%p)
