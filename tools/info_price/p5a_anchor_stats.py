# -*- coding: utf-8 -*-
"""汇总：按锚点类型的定位成功数、55 行候选中各锚点覆盖、仍歧义数。"""
import csv, os, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
a = list(csv.DictReader(open(os.path.join(GATE, "p5a3.csv"), encoding="utf-8-sig")))
print("三页 65 行：")
print("  按锚点×判定：", dict(Counter((x["锚点"] if x["判定"] == "候选" else "(未取到)", x["判定"]) for x in a)))
print("  锚点分布（全部 65 行）：", dict(Counter(x["锚点"] for x in a)))
c = [x for x in a if x["判定"] == "候选"]
print("  候选 %d：价格锚 %d、名称锚 %d；歧义 %d、无单位词 %d"
      % (len(c), sum(1 for x in c if x["锚点"] == "价格"), sum(1 for x in c if x["锚点"] == "名称"),
         sum(1 for x in a if x["判定"] == "歧义"), sum(1 for x in a if x["判定"] == "无单位词")))

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
db = {r["id"]: dict(r) for r in con.execute("select id,price,seq from info_price")}
con.close()
cand55 = list(csv.DictReader(open(os.path.join(GATE, "P5_2021-06_单位候选.csv"), encoding="utf-8-sig")))
pa = sum(1 for r in cand55 if db[int(r["id"])]["price"]) 
print("\n55 行候选：价格非空（可用价格锚）%d、价格空（须序号锚）%d" % (pa, len(cand55) - pa))
print("55 行里有 seq 的：%d" % sum(1 for r in cand55 if str(db[int(r["id"])]["seq"] or "").strip().isdigit()))
