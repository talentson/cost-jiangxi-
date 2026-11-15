# -*- coding: utf-8 -*-
"""同签名排查：单位 t/T/吨 且 单价 < 100 的全部行（判断 6 行是否已是全集）。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
rs = c.execute("""select id,period,page,name,ifnull(spec,'') spec,unit,price,usable
                  from info_price where ifnull(unit,'') in ('T','t','吨') and ifnull(price,0)<100
                  order by price""").fetchall()
print("单位 t/T/吨 且 单价<100：%d 行" % len(rs))
for r in rs:
    print("   %-7s %-8s p%-4s %-18s %-10s 单位%-3r 价%-8s usable=%s" % r)
c.close()
