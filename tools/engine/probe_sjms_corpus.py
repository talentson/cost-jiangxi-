# -*- coding: utf-8 -*-
"""探针：语料表头 + gld 对接键。只读。"""
import csv, io, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")

SRC = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
GLD = r"D:\dsh\计价软件\out\gld.sqlite"

for fn in ("定额库.csv", "消耗量.csv", "17定额_费用定额费率表.csv", "清单计算规则.csv"):
    p = os.path.join(SRC, fn)
    print("==", fn, "exists", os.path.exists(p), "size", os.path.getsize(p) if os.path.exists(p) else 0)
    if not os.path.exists(p):
        continue
    with io.open(p, encoding="utf-8-sig", newline="") as f:
        r = csv.reader(f)
        head = next(r)
        print("   cols(%d): %s" % (len(head), head))
        for i in range(2):
            try:
                print("   row:", next(r))
            except StopIteration:
                break

for fn in ("fee2017.json",):
    p = os.path.join(SRC, fn)
    print("==", fn, "exists", os.path.exists(p), os.path.getsize(p) if os.path.exists(p) else 0)
    if os.path.exists(p):
        import json
        d = json.load(io.open(p, encoding="utf-8"))
        print("   type", type(d).__name__, list(d)[:6] if isinstance(d, dict) else len(d))

print("\n== gld.sqlite ==")
c = sqlite3.connect(GLD)
for (t,) in c.execute("select name from sqlite_master where type='table' order by 1"):
    n = c.execute("select count(*) from %s" % t).fetchone()[0]
    print("  %-16s %d" % (t, n))
print("  norm_item cols:", [r[1] for r in c.execute("pragma table_info(norm_item)")])
print("  books:")
for b, n in c.execute("select book,count(*) from norm_item group by book order by 2 desc limit 12"):
    print("    %-60s %d" % (b, n))
c.close()
