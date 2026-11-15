# -*- coding: utf-8 -*-
"""修正规则集身份：
   1,710 行 = GB50500-2013 清单计量规则（Code 100% 九位、DBID=1723）
   19,169 行 = **江西2017序列定额计算规则**（Code 0% 九位；DBID 2596 共 16,150 + 2595 共 3,019）
   2024 清单规则 = 缺（清单数据.dat 加密容器，GTJBQRulesData 装的其实是定额规则）
"""
import os, csv, re, sqlite3, collections

OD = r"D:\dsh\计价软件\out"
DB = os.path.join(OD, "gld.sqlite")
F24 = os.path.join(OD, "gsp_24清单_工程量计算规则_0.csv")

rows = list(csv.DictReader(open(F24, encoding="utf-8-sig", newline="")))
dbid = collections.Counter(r.get("DBID", "") for r in rows)
name_map = {"2595": "江西省房屋建筑与装饰工程消耗量定额(2017)",
            "2596": "江西省通用安装工程消耗量定额(2017)"}
print("19,169 行覆盖的定额库：")
for k, v in dbid.most_common():
    print("   DBID %-6s %6d 行  %s" % (k, v, name_map.get(k, "?")))

con = sqlite3.connect(DB)
c = con.cursor()
# 改 bq_rule 的 standard 标签
n1 = c.execute("SELECT COUNT(*) FROM bq_rule WHERE standard='GB/T50500-2024'").fetchone()[0]
c.execute("UPDATE bq_rule SET standard='定额计算规则-江西2017序列' WHERE standard='GB/T50500-2024'")
# 重建 standard_registry 的规则类行
c.execute("DELETE FROM standard_registry WHERE domain IN ('清单计算规则','定额计算规则')")
c.execute("INSERT INTO standard_registry VALUES(?,?,?,?,?,?,?)",
          ("清单计算规则", "GB50500-2013", "工程量清单项目计量规范(2013)-江西", "", 1710,
           "gsp_13清单_工程量计算规则_0.csv", "Code 100% 九位清单编码；DBID=1723"))
c.execute("INSERT INTO standard_registry VALUES(?,?,?,?,?,?,?)",
          ("定额计算规则", "江西2017序列", "房建装饰 2595 + 通用安装 2596 两册", "", 19169,
           "gsp_24清单_工程量计算规则_0.csv",
           "Code 为定额编号(非九位)；DBID 2596=16150、2595=3019；文件名带'清单'是历史误标"))
c.execute("INSERT INTO standard_registry VALUES(?,?,?,?,?,?,?)",
          ("清单计算规则", "GB/T50500-2024", "工程量清单项目计量标准(2024-江西)", "", 0,
           "(缺)", "**缺口**：2024 清单库 清单数据.dat 为加密容器；GTJBQRulesData 实为定额规则"))
con.commit()
print("")
print("bq_rule 标签改行数 =", n1)
for r in c.execute("SELECT domain, standard_key, record_count FROM standard_registry WHERE domain LIKE '%规则%'"):
    print("   ", r)
for r in c.execute("SELECT standard, COUNT(*) FROM bq_rule GROUP BY standard"):
    print("   bq_rule:", r)
con.close()
