# -*- coding: utf-8 -*-
"""收尾核对（只读）：全库 unusable 合计、no_reason、2021-06 池与五数。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
cur = c.cursor()

print("== 全库 ==")
print("  行 %d｜usable=1 %d｜unusable %d"
      % (cur.execute("select count(*) from info_price").fetchone()[0],
         cur.execute("select count(*) from info_price where usable=1").fetchone()[0],
         cur.execute("select count(*) from info_price where usable=0").fetchone()[0]))
print("  no_reason（usable=0 且 he/sr 皆空）%d"
      % cur.execute("""select count(*) from info_price where usable=0
                       and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''""").fetchone()[0])

print("\n== 2021-06 ==")
for lab, sql in (("总行", "select count(*) from info_price where issue='2021-06'"),
                 ("usable=0", "select count(*) from info_price where issue='2021-06' and usable=0"),
                 ("池（景德镇市本级）", """select count(*) from info_price where issue='2021-06'
                     and price_scope='CITY_市本级' and city like '%景德镇%'"""),
                 ("池 usable=1", """select count(*) from info_price where issue='2021-06'
                     and price_scope='CITY_市本级' and city like '%景德镇%' and usable=1""")):
    print("  %-18s %d" % (lab, cur.execute(sql).fetchone()[0]))

print("\n  池内不可用 10 行：")
for r in cur.execute("""select page,name,ifnull(spec,'') spec,unit,price,ifnull(suspect_reason,'') sr,
                        ifnull(unit_norm,'') un,ifnull(unit_status,'') us
                        from info_price where issue='2021-06' and price_scope='CITY_市本级'
                        and city like '%景德镇%' and usable=0"""):
    print("    p%-4s %-16s %-6s 单位%-5r 价%-9s %-13s %s"
          % (r["page"], r["name"][:16], r["spec"][:6], r["unit"], r["price"], r["sr"], r["un"] or "-"))
c.close()
