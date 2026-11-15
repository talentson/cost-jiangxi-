# -*- coding: utf-8 -*-
"""取证① 生石灰两条价 ② 砂子体积口径：先从库里定位行，再给出裁图参数。"""
import os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
PROJ = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "project.db")

con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
print("== 2021-06 生石灰 ==")
for r in con.execute("""select page,seq,name,spec,unit,city,price,tax,unit_status,price_scope
                        from info_price where issue='2021-06' and name like '%生石灰%' order by page"""):
    print("  p%-4s 序%-4s %s | 规格=%s | 单位=%r | 市=%s | 价=%s | 税=%s | %s | %s" % r)
print("\n== 2021-06 中粗砂 / 砂 ==")
for r in con.execute("""select page,seq,name,spec,unit,city,price,tax,unit_status,price_scope
                        from info_price where issue='2021-06' and (name like '%砂%' and name not like '%砂浆%')
                        and price between 150 and 300 order by price"""):
    print("  p%-4s 序%-4s %s | 规格=%s | 单位=%r | 市=%s | 价=%s | %s | %s" % tuple(r))
con.close()

print("\n== 合盛路 resource_version src_row=37 ==")
c = sqlite3.connect("file:" + PROJ + "?mode=ro", uri=True)
try:
    for r in c.execute("""select id,ver,kind,code,name,spec,unit,budget_price,market_price,qty,amount,src_row
                          from resource_version where src_row=37"""):
        print("  ", r)
    print("  该工程全部砂行：")
    for r in c.execute("""select id,kind,code,name,spec,unit,budget_price,market_price,qty,src_row
                          from resource_version where name like '%砂%' limit 8"""):
        print("   ", r)
except sqlite3.OperationalError as e:
    print("  ERR", e)
c.close()

