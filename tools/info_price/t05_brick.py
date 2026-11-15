# -*- coding: utf-8 -*-
"""追标准砖 407.77：按除税反推（×1.13 / ×1.03）在库里找含税原值。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
c = sqlite3.connect(DB)
cols = "id,issue,page,seq,name,spec,unit,price,city,tax"
print("== 407.77 附近（±6）==")
for r in c.execute("select %s from info_price where abs(price-407.77)<6 order by price" % cols):
    print(r)
print("\n== 反推含税值：407.77*1.13=460.78 / *1.03=420.00 ==")
for target in (460.78, 420.0, 461.0):
    for r in c.execute("select %s from info_price where abs(price-?)<0.06" % cols, (target,)):
        print(r)
print("\n== 名称含砖、2021、价 390–430 ==")
for r in c.execute("select %s from info_price where issue like '2021%%' and name like '%%砖%%' and price between 390 and 430" % cols):
    print(r)
print("\n== 名称含砖、2021、含税后落在 407.77 的（price/1.13 或 /1.03 四舍五入=407.77）==")
for r in c.execute("select %s from info_price where issue like '2021%%' and name like '%%砖%%'" % cols):
    for d in (1.13, 1.03, 1.09):
        if abs(round(r[7]/d, 2) - 407.77) < 0.006:
            print("DIV", d, r)
c.close()
