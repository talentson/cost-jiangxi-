# -*- coding: utf-8 -*-
"""把横竖版冲突行从库中剔除（两条价都不入价）。依据 _gate/layout_conflict/*.csv。
用法：python drop_layout_conflicts.py [--dry]
"""
import csv, glob, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
CN = os.path.join(WS, "out", "信息价", "_gate", "layout_conflict")
dry = "--dry" in sys.argv
con = sqlite3.connect(DB)
cur = con.cursor()
n = 0
for p in sorted(glob.glob(os.path.join(CN, "*.csv"))):
    for r in csv.DictReader(open(p, encoding="utf-8-sig")):
        prices = set()
        for s in (r["横版价"], r["竖版价"]):
            for x in s.strip("[]").split(","):
                x = x.strip().strip("'")
                try:
                    prices.add(round(float(x), 2))
                except ValueError:
                    pass
        for pr in prices:
            q = """delete from info_price where issue=? and city=? and name=? and ifnull(spec,'')=?
                   and ifnull(unit,'')=? and abs(ifnull(price,0)-?)<0.011"""
            if not dry:
                cur.execute(q, (r["期号"], r["城市"], r["材料名称"], r["规格"], r["单位"], pr))
                n += cur.rowcount
            else:
                n += cur.execute(q.replace("delete from", "select count(*) from"), ()).fetchone()[0] if False else 0
if not dry:
    con.commit()
print(("DRY " if dry else "") + "已剔除冲突行 %d 行" % n)
if not dry:
    print("全库剩 %d 行" % cur.execute("select count(*) from info_price").fetchone()[0])
con.close()
