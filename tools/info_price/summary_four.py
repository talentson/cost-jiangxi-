# -*- coding: utf-8 -*-
"""汇总四项：全库 unusable、no_reason、2021-06 五数、池。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
q = lambda s: c.execute(s).fetchone()[0]
print("全库行 %d｜unusable %d（%.3f%%）｜usable=1 %d"
      % (q("select count(*) from info_price"), q("select count(*) from info_price where usable=0"),
         100.0 * q("select count(*) from info_price where usable=0") / q("select count(*) from info_price"),
         q("select count(*) from info_price where usable=1")))
print("no_reason（usable=0 且 he/sr 皆空）：%d"
      % q("""select count(*) from info_price where usable=0
             and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''"""))
print("2021-06：行 %d｜unusable %d｜硬错误 %d = %.3f%%"
      % (q("select count(*) from info_price where issue='2021-06'"),
         q("select count(*) from info_price where issue='2021-06' and usable=0"),
         q("select count(*) from info_price where issue='2021-06' and ifnull(hard_error,'')<>''"),
         100.0 * q("select count(*) from info_price where issue='2021-06' and ifnull(hard_error,'')<>''")
         / q("select count(*) from info_price where issue='2021-06'")))
print("池 176：%d｜可用 %d｜不可用 %d"
      % (q("""select count(*) from info_price where issue='2021-06' and price_scope='CITY_市本级' and city like '%景德镇%'"""),
         q("""select count(*) from info_price where issue='2021-06' and price_scope='CITY_市本级' and city like '%景德镇%' and usable=1"""),
         q("""select count(*) from info_price where issue='2021-06' and price_scope='CITY_市本级' and city like '%景德镇%' and usable=0""")))
c.close()
