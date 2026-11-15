# -*- coding: utf-8 -*-
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
c.row_factory = sqlite3.Row
q = """select page,name,ifnull(spec,'') spec,unit,price,ifnull(suspect_reason,'') sr,
              ifnull(unit_norm,'') un,ifnull(unit_status,'') us,usable
       from info_price where issue='2021-06'
       and name in ('镀锌角钢≤10#','镀锌扁钢≤100mm','镀锌工字钢≤18#','不锈钢板≤4mm',
                    '花纹钢板≤20mm','乳化沥青(进口)','镀锌钢板0=1.0mm','镀锌钢板6=0.75mm','内墙铝塑板')
       and (price_scope='CITY_市本级' and city like '%景德镇%' or unit='n²')"""
print("2021-06 十行原因码核对：")
for r in c.execute(q):
    print("  p%-4s %-16s %-6s 单位%-6r 价%-9s 原因%-14s 推断单位%-6s 状态%-10s usable=%s"
          % (r["page"], r["name"][:16], r["spec"][:6], r["unit"], r["price"],
             r["sr"] or "-", r["un"] or "-", r["us"] or "-", r["usable"]))
print("\n全库无因排除：%d" % c.execute("""select count(*) from info_price where usable=0
      and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''""").fetchone()[0])
print("2021-06 无因排除：%d" % c.execute("""select count(*) from info_price where issue='2021-06' and usable=0
      and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''""").fetchone()[0])
c.close()
