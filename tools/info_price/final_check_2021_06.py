# -*- coding: utf-8 -*-
"""核 OCR 修复残留是否为 0，并打印 2021-06 定稿五数。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
cur = c.cursor()
print("price_src='OCR_REPAIR'：%d" % cur.execute("select count(*) from info_price where price_src='OCR_REPAIR'").fetchone()[0])
print("price_ocr_before 非空：%d" % cur.execute("select count(*) from info_price where price_ocr_before is not null").fetchone()[0])
q = lambda s: cur.execute(s).fetchone()[0]
print("\n2021-06：行 %d｜usable=0 %d｜硬错误 %d｜占比 %.3f%%"
      % (q("select count(*) from info_price where issue='2021-06'"),
         q("select count(*) from info_price where issue='2021-06' and usable=0"),
         q("select count(*) from info_price where issue='2021-06' and ifnull(hard_error,'')<>''"),
         100.0 * q("select count(*) from info_price where issue='2021-06' and ifnull(hard_error,'')<>''")
         / q("select count(*) from info_price where issue='2021-06'")))
print("分项：UNIT_MISSING %d｜UNIT_WRONG %d｜seq %d｜city %d｜no_reason %d"
      % (q("select count(*) from info_price where issue='2021-06' and suspect_reason='UNIT_MISSING'"),
         q("select count(*) from info_price where issue='2021-06' and suspect_reason='UNIT_WRONG'"),
         q("select count(*) from info_price where issue='2021-06' and suspect_reason='序号连带列错位'"),
         q("select count(*) from info_price where issue='2021-06' and suspect_reason='CITY_UNKNOWN'"),
         q("""select count(*) from info_price where issue='2021-06' and usable=0
              and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''""")))
print("池：%d / 可用 %d / 不可用 %d"
      % (q("""select count(*) from info_price where issue='2021-06' and price_scope='CITY_市本级' and city like '%景德镇%'"""),
         q("""select count(*) from info_price where issue='2021-06' and price_scope='CITY_市本级' and city like '%景德镇%' and usable=1"""),
         q("""select count(*) from info_price where issue='2021-06' and price_scope='CITY_市本级' and city like '%景德镇%' and usable=0""")))
c.close()
