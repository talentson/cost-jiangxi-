# -*- coding: utf-8 -*-
"""核对 Chief 第 1–4 项与第 5 项（池口径）当前值。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
cur = c.cursor()
print("review_flag：", dict((r[0] or '(空)', r[1]) for r in cur.execute(
    "select review_flag,count(*) from info_price group by review_flag")))
print("无因排除（全库）：%d" % cur.execute("""select count(*) from info_price where usable=0
      and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''""").fetchone()[0])
print("2021-06 usable=0：%d" % cur.execute("select count(*) from info_price where issue='2021-06' and usable=0").fetchone()[0])
print("  其中 hard_error：%d" % cur.execute("select count(*) from info_price where issue='2021-06' and ifnull(hard_error,'')<>''").fetchone()[0])
print("  其中 suspect_reason='CITY_UNKNOWN'：%d" % cur.execute("""select count(*) from info_price
      where issue='2021-06' and usable=0 and suspect_reason='CITY_UNKNOWN'""").fetchone()[0])
print("池：", cur.execute("""select count(*) from info_price where issue='2021-06'
      and price_scope='CITY_市本级' and city like '%景德镇%'""").fetchone()[0],
      "可用", cur.execute("""select count(*) from info_price where issue='2021-06'
      and price_scope='CITY_市本级' and city like '%景德镇%' and usable=1""").fetchone()[0])
c.close()
