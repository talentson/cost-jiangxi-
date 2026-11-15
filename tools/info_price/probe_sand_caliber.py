# -*- coding: utf-8 -*-
"""砂子口径取证的数据侧：2021-06 砂类价 + 合盛路 src_row=37 的定额/材料行。"""
import os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
PROJ = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "project.db")

con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
print("== 2021-06 砂类（价 150~300）==")
q = """select page,seq,name,spec,unit,city,price,unit_status,price_scope
       from info_price where issue='2021-06' and name like '%砂%' and name not like '%砂浆%'
       and price between 150 and 300 order by price"""
for page, seq, name, spec, unit, city, price, st, scope in con.execute(q):
    print("  p%-4s 序%-4s %-10s 规格=%-14s 单位=%-4r 市=%-5s 价=%-7s %-11s %s"
          % (page, seq, name, spec, unit, city, price, st, scope))
print("\n== 2021-06 砂类（全量，看有哪些档） ==")
for page, name, spec, unit, price in con.execute(
        """select page,name,ifnull(spec,''),ifnull(unit,''),price from info_price
           where issue='2021-06' and name like '%砂%' and name not like '%砂浆%'
           group by name,spec,unit,price order by name,price limit 40"""):
    print("  p%-4s %-10s 规格=%-16s 单位=%-4r 价=%s" % (page, name, spec, unit, price))
con.close()

print("\n== 合盛路 resource_version src_row=37 ==")
c = sqlite3.connect("file:" + PROJ + "?mode=ro", uri=True)
cols = [x[1] for x in c.execute("pragma table_info(resource_version)")]
print("  列：", cols)
try:
    for r in c.execute("select * from resource_version where src_row=37"):
        print("  ", dict(zip(cols, r)))
    print("  砂类材料行：")
    for r in c.execute("""select id,kind,code,name,spec,unit,budget_price,market_price,qty,src_row
                          from resource_version where name like '%砂%' limit 6"""):
        print("   ", r)
except sqlite3.OperationalError as e:
    print("  ERR", e)
# 定额子目里砂的消耗量与单位说明
print("\n== boq_subitem / conversion（若含砂的单位说明） ==")
for t in ("boq_subitem", "conversion_instance"):
    try:
        for r in c.execute('select * from "%s" limit 3' % t):
            print("  %s: %s" % (t, str(r)[:180]))
    except sqlite3.OperationalError as e:
        print("  %s ERR %s" % (t, e))
c.close()
