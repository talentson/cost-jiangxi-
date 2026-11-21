# -*- coding: utf-8 -*-
"""算出真正新增（不在已有 806 条里）的配对条数。只读。"""
import csv, os, sys
sys.path.insert(0, r"D:\dsh\计价软件")
from tools.engine import extract_nas_pairs as E
sys.stdout.reconfigure(encoding="utf-8")
INV = r"D:\dsh\计价软件\out\nas_table09_gold_inventory.csv"
BASE = r"D:\dsh\计价软件\out\bill_quota_map_nas.csv"
WORK = r"D:\dsh\计价软件\_tmp\lo_hits"

old = {(r["清单编码"], r["定额编号"]) for r in csv.DictReader(open(BASE, encoding="utf-8-sig"))}
inv = [r for r in csv.DictReader(open(INV, encoding="utf-8-sig")) if int(r["配对条数"]) > 0]
newpairs, per = set(), []
for r in inv:
    p = r["绝对路径"]
    if p.lower().endswith((".xlsx", ".xlsm")):
        q = p
    else:
        c = [f for f in os.listdir(WORK) if f.endswith(".xlsx") and os.path.splitext(os.path.basename(p))[0] in f]
        q = os.path.join(WORK, c[0]) if c else ""
    if not q:
        continue
    ps = E.pairs_with_billname_from_book(q)
    np_ = [x for x in ps if (x[0], x[2]) not in old]
    per.append((os.path.basename(p), len(ps), len(np_)))
    newpairs |= {(x[0], x[2]) for x in np_}
per.sort(key=lambda t: -t[2])
print("新增去重配对 %d 条" % len(newpairs))
for n, a, b in per[:8]:
    print("  %-40s 总 %-4d 新增 %-4d" % (n[:40], a, b))
