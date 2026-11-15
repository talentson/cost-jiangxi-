# -*- coding: utf-8 -*-
"""① 修单位前后 usable 分布对比（证明没顺带放行）
   ② p87 回归用例：页标题必须判出「九江」"""
import json, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
BAK=r"D:\dsh\计价软件\out\信息价\_变体\info_price_before_unitfix_20261114.sqlite"
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
con.execute("attach database ? as bak",(BAK,))
cur=con.cursor()
ids=[r[0] for r in cur.execute("""select id from info_price where ifnull(unit_fix,'')<>''
    and (unit_fix like 'm2→m3%' or unit_fix like 'm2→m3 %')""")]
print("有 unit_fix 的行 %d 条"%len(ids))
if ids:
    q=",".join("?"*len(ids))
    now=cur.execute("select ifnull(usable,1),count(*) from info_price where id in (%s) group by 1"%q,ids).fetchall()
    was=cur.execute("select ifnull(usable,1),count(*) from bak.info_price where id in (%s) group by 1"%q,ids).fetchall()
    print("  改后 usable 分布：",dict(now))
    print("  改前 usable 分布：",dict(was))
    print("  结论：%s"%("PASS 未顺带放行" if dict(now)==dict(was) else "FAIL 有行被放行"))
    # 全库总量
    a=cur.execute("select ifnull(usable,1),count(*) from info_price group by 1").fetchall()
    b=cur.execute("select ifnull(usable,1),count(*) from bak.info_price group by 1").fetchall()
    print("  全库改后：%s ｜ 改前：%s"%(dict(a),dict(b)))
print("\n② p87 回归用例")
OCR=r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl"
order=defaultdict(list)
for line in open(OCR,encoding="utf-8"):
    try: d=json.loads(line)
    except: continue
    try: pg=int(float(str(d.get("page")).strip()))
    except: continue
    t=(d.get("text") or "").strip()
    if t: order[pg].append(t)
head=" ".join(order.get(87,[])[:6])
ok = ("九江市" in head) and ("新增" in head)
print("  p87 页首：%r"%head[:90])
print("  回归断言（判出九江）：%s"%("PASS" if ok else "FAIL"))
