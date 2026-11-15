# -*- coding: utf-8 -*-
"""定位逐期恒等式 ±1 的来源：CSV 的 note_misread_rows 与库内按 period 统计的 H5 行数比对。"""
import csv, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
CSV = r"D:\dsh\计价软件\out\信息价\_gate\逐期隔离与推断.csv"
con = sqlite3.connect(DB)
cur = con.cursor()
lib = dict(cur.execute("""select period, count(*) from info_price
        where hard_error like '%H5_NOTE_MISREAD%' group by period""").fetchall())
rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
diff = []
for r in rows:
    p = r["period"]; c = int(r["note_misread_rows"]); l = lib.get(p, 0)
    if c != l:
        diff.append((p, c, l))
print("CSV note 与库内 H5 按 period 不一致的期次：%d" % len(diff))
for p, c, l in diff:
    print("   %-8s CSV %-5d 库内 %-5d" % (p, c, l))
print("\n库内 H5 合计 %d；CSV 合计 %d" % (sum(lib.values()), sum(int(r["note_misread_rows"]) for r in rows)))
# 组合标记行
print("\n同时含 H3 与 H5 的行：")
for r in cur.execute("""select issue,period,page,name,hard_error from info_price
        where hard_error like '%H3_%' and hard_error like '%H5_%'"""):
    print("   %s p%s %s  %s" % (r[0], r[2], r[3][:20], r[4]))
con.close()
