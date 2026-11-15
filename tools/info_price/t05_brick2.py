# -*- coding: utf-8 -*-
"""精确追 407.77：只查 2021、city='全省'、名称含砖、价 410–430 的行。"""
import csv, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
c = sqlite3.connect(DB)
print("== 2021 全省 砖类 价 410-430 ==")
for r in c.execute("""select id,issue,page,seq,name,spec,unit,price,tax from info_price
        where issue like '2021%' and trim(city)='全省' and name like '%砖%'
        and price between 410 and 430 order by price"""):
    print(r)
print("\n== 2021 全省 价=420 全部（不限名称）==")
for r in c.execute("""select id,issue,page,seq,name,unit,price,tax from info_price
        where issue like '2021%' and trim(city)='全省' and abs(price-420)<0.02"""):
    print(r)
print("\n== 2021 全省 价=407.77*1.13=460.78 附近 ==")
for r in c.execute("""select id,issue,page,seq,name,unit,price,tax from info_price
        where issue like '2021%' and trim(city)='全省' and price between 460.5 and 461.1"""):
    print(r)
c.close()

att = {(r["期次"], r["页"]): r for r in csv.DictReader(open(os.path.join(GATE, "L3L4_页序城市推断.csv"), encoding="utf-8-sig"))
       if r["期次"].startswith("2021")}
print("\n== 候选页归属 ==")
for iss, pg in [("2021-06", "131"), ("2021-06", "111"), ("2021-06", "140"), ("2021-06", "142")]:
    r = att.get((iss, pg))
    if r:
        print("%s p%s -> %s | %s | %s" % (iss, pg, r["城市归属"], r["分节类型"], r["分节头标题"][:36]))
