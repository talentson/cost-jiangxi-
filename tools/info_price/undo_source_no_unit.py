# -*- coding: utf-8 -*-
"""撤销 SOURCE_NO_UNIT 口径（Chief 否掉：单位列存在，属逐行漏读，不是源表无单位）。
清掉该标记后由 hard_error_gate 重新判回 H3_UNIT_MISSING。
"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
cur = con.cursor()
n = cur.execute("select count(*) from info_price where suspect_reason='SOURCE_NO_UNIT'").fetchone()[0]
cur.execute("update info_price set suspect_reason=null where suspect_reason='SOURCE_NO_UNIT'")
cur.execute("delete from info_meta where key='source_no_unit'")
con.commit()
print("撤销 SOURCE_NO_UNIT 标记 %d 行；info_meta 条目已删" % n)
con.close()
