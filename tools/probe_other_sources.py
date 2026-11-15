# -*- coding: utf-8 -*-
"""看 price_source 的「其他」16 行是什么，决定能否补级别。"""
import sqlite3

DB = r"D:\dsh\计价软件\out\gld_derived.sqlite"
con = sqlite3.connect(DB)
c = con.cursor()
print("== 16 行非标准 price_source")
rows = c.execute("""SELECT price_source, COUNT(*) FROM material_swap_pool
                    WHERE price_source IS NOT NULL AND price_source<>''
                      AND price_source NOT LIKE '材料价格库:价格信息[%'
                      AND price_source NOT LIKE '消耗量.csv:%'
                    GROUP BY price_source""").fetchall()
for src, n in rows:
    print("   %-60r %d" % (src[:60], n))

print("")
print("== 全部 price_source 前缀分布")
for src, n in c.execute("""SELECT CASE
        WHEN price_source IS NULL OR price_source='' THEN '(空)'
        WHEN price_source LIKE '材料价格库:价格信息[%' THEN '材料价格库:价格信息[...]'
        WHEN price_source LIKE '消耗量.csv:%' THEN '消耗量.csv:*.des'
        ELSE '其他' END AS k, COUNT(*)
      FROM material_swap_pool GROUP BY k"""):
    print("   %-32s %d" % (src, n))

print("")
print("== 其他类的样例 5 行")
for r in c.execute("""SELECT member_code, member_name, price, price_source, price_status
                      FROM material_swap_pool
                      WHERE price_source IS NOT NULL AND price_source<>''
                        AND price_source NOT LIKE '材料价格库:价格信息[%'
                        AND price_source NOT LIKE '消耗量.csv:%' LIMIT 5"""):
    print("   ", r)
con.close()
