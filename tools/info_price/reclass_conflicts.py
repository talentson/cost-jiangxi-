# -*- coding: utf-8 -*-
"""按 Chief 判：V01–V06 横版行 usable=0 + conflict_flag=PARSE_ERROR_横版，竖版行 usable=1。
行数不变（278,570）。依据 _gate/横竖版冲突_逐组明细.csv。
用法：python reclass_conflicts.py
"""
import csv, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
DET = os.path.join(WS, "out", "信息价", "_gate", "横竖版冲突_逐组明细.csv")


def prices(s):
    out = []
    for x in str(s).split("/"):
        try:
            out.append(round(float(x), 2))
        except ValueError:
            pass
    return out


con = sqlite3.connect(DB)
cur = con.cursor()
n_bad = n_good = 0
for r in csv.DictReader(open(DET, encoding="utf-8-sig")):
    hp, vp = prices(r["横版价"]), prices(r["竖版价"])
    for p in hp:
        cur.execute("""update info_price set usable=0, conflict_flag='PARSE_ERROR_横版'
                       where issue=? and city=? and name=? and ifnull(spec,'')=? and ifnull(unit,'')=?
                       and abs(ifnull(price,0)-?)<0.011""",
                    (r["issue"], r["city"], r["name"], r["spec"], r["unit"], p))
        n_bad += cur.rowcount
    for p in vp:
        cur.execute("""update info_price set usable=1, conflict_flag=null
                       where issue=? and city=? and name=? and ifnull(spec,'')=? and ifnull(unit,'')=?
                       and abs(ifnull(price,0)-?)<0.011""",
                    (r["issue"], r["city"], r["name"], r["spec"], r["unit"], p))
        n_good += cur.rowcount
con.commit()
tot = cur.execute("select count(*) from info_price").fetchone()[0]
u0 = cur.execute("select count(*) from info_price where usable=0").fetchone()[0]
print("改判：横版置不可用 %d 行、竖版恢复可用 %d 行；总行数 %d（不变）、usable=0 %d" % (n_bad, n_good, tot, u0))
for r in cur.execute("""select issue, city, name, spec, price, usable, conflict_flag from info_price
                        where conflict_flag is not null order by issue, city, price"""):
    print("  %-22s %-4s %-12s %-14s %8.2f usable=%s %s" % (r[0][:22], r[1], r[2][:12], r[3][:14], r[4], r[5], r[6]))
con.close()
