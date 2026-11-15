# -*- coding: utf-8 -*-
"""收尾核对：13 行状态、景德镇可用行数、水电单价、硬错误样例。"""
import sqlite3, sys
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()

print("== 2021-06 总体 ==")
for q, lab in [("select count(*) from info_price where issue='2021-06'", "总行"),
               ("select count(*) from info_price where issue='2021-06' and usable=1", "usable=1"),
               ("select count(*) from info_price where issue='2021-06' and price_scope='CITY_市本级' and city like '%景德镇%'", "景德镇市本级 总"),
               ("select count(*) from info_price where issue='2021-06' and price_scope='CITY_市本级' and city like '%景德镇%' and usable=1", "景德镇市本级 usable=1")]:
    print("   %-22s %d" % (lab, cur.execute(q).fetchone()[0]))

print("\n== 水 / 电（2021-06 p65）==")
for r in cur.execute("""select page,name,unit,price,usable,ifnull(unit_norm,'') un,ifnull(suspect_reason,'') why
                        from info_price where issue='2021-06' and page=65 and name in ('水','电')"""):
    print("   p%s %-3s 单位%-5s 价%-6s usable=%s unit_norm=%-5s 原因=%s"
          % (r["page"], r["name"], r["unit"], r["price"], r["usable"], r["un"], r["why"] or "-"))

print("\n== 杉木板、枋料 ==")
for r in cur.execute("""select page,unit,price,usable,ifnull(unit_norm,'') un,ifnull(unit_src,'') src
                        from info_price where issue='2021-06' and name like '杉木板%'"""):
    print("   p%s 原文单位%-4s 价%-8s usable=%s unit_norm=%-4s src=%s"
          % (r["page"], r["unit"], r["price"], r["usable"], r["un"], r["src"] or "-"))

print("\n== 2023–26 残留硬错误 top12（按价格降序）==")
for r in cur.execute("""select issue,page,name,ifnull(spec,'') spec,unit,price,hard_error
                        from info_price where hard_error is not null and hard_error<>''
                        and (hard_error not like '%H5_%' and hard_error not like '%INFERRED%')
                        and issue not like '2021%' order by price desc limit 12"""):
    print("   %-10s p%-4s %-22s 单位%-6r 价%-10s %s"
          % (r["issue"][:10], r["page"], r["name"][:22], r["unit"], r["price"], r["hard_error"]))

print("\n== 全库 usable 分布 ==")
for r in cur.execute("select usable,count(*) c from info_price group by usable"):
    print("   usable=%s  %d" % (r["usable"], r["c"]))
con.close()
