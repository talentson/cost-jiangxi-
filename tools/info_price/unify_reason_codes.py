# -*- coding: utf-8 -*-
"""统一原因码：硬错误里的单位类也写 suspect_reason（空→UNIT_MISSING，非空认不出→UNIT_WRONG）。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
c = sqlite3.connect(DB)
cur = c.cursor()
cur.execute("""update info_price set suspect_reason='UNIT_MISSING'
               where ifnull(hard_error,'') like '%H3_UNIT_MISSING%'
               and ifnull(suspect_reason,'') not in ('UNIT_MISSING')""")
print("hard_error=UNIT_MISSING 补原因 %d 行" % cur.rowcount)
cur.execute("""update info_price set suspect_reason='UNIT_WRONG'
               where ifnull(hard_error,'') like '%H3_UNIT_UNRECOGNIZABLE%'
               and ifnull(suspect_reason,'') not in ('UNIT_WRONG')""")
print("hard_error=UNIT_UNRECOGNIZABLE 补原因 %d 行" % cur.rowcount)
c.commit()
print("无因排除 %d 行" % cur.execute("""select count(*) from info_price where usable=0
      and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''""").fetchone()[0])
c.close()
