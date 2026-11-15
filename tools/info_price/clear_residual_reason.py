# -*- coding: utf-8 -*-
"""清残标：id 145680–145685（unit='月', city='全省'）6 行的 suspect_reason（原 UNIT_WRONG），
并断言 usable=1 的行里不再出现 UNIT_WRONG / UNIT_MISSING。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
cur = con.cursor()

print("改前 6 行：")
for r in cur.execute("""select id,issue,page,name,unit,city,price,usable,ifnull(suspect_reason,'') sr,
                        ifnull(hard_error,'') he from info_price where id between 145680 and 145685"""):
    print("   %s p%-4s %-14s 单位%-4r %-5s usable=%s 原因=%-11s he=%s"
          % (r["id"], r["page"], r["name"][:14], r["unit"], r["city"], r["usable"], r["sr"] or "-", r["he"] or "-"))

cur.execute("""update info_price set suspect_reason=null
               where id between 145680 and 145685 and unit='月' and city='全省'""")
con.commit()
print("\n已清 %d 行 suspect_reason" % cur.rowcount)

bad = cur.execute("""select count(*) from info_price where usable=1
                     and ifnull(suspect_reason,'') in ('UNIT_WRONG','UNIT_MISSING')""").fetchone()[0]
print("断言 usable=1 且原因属 UNIT_WRONG/UNIT_MISSING 的行：%d → %s" % (bad, "PASS" if bad == 0 else "FAIL"))
print("\n全库：usable=1 %d｜usable=0 %d｜合计 %d"
      % (cur.execute("select count(*) from info_price where usable=1").fetchone()[0],
         cur.execute("select count(*) from info_price where usable=0").fetchone()[0],
         cur.execute("select count(*) from info_price").fetchone()[0]))
print("usable=0 且 hard_error 非空 %d（含 H5）｜H1/H2/H3 %d"
      % (cur.execute("select count(*) from info_price where usable=0 and ifnull(hard_error,'')<>''").fetchone()[0],
         cur.execute("""select count(*) from info_price where ifnull(hard_error,'')<>''
                        and (hard_error like 'H1_%' or hard_error like 'H2_%' or hard_error like 'H3_%')""").fetchone()[0]))
con.close()
