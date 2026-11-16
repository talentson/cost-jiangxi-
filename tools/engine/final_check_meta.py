# -*- coding: utf-8 -*-
"""终检：meta 文本、数据未动、Cazde01 空名称计数。只读。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect("file:D:/dsh/计价软件/out/sjms_quota.sqlite?mode=ro", uri=True)
print("diff_norm_vs_quota:")
print(c.execute("select value from quota_meta where key='diff_norm_vs_quota'").fetchone()[0])
print("\nquota %d ｜ consumption %d ｜ material_price %d"
      % (c.execute("select count(*) from quota").fetchone()[0],
         c.execute("select count(*) from consumption").fetchone()[0],
         c.execute("select count(*) from material_price").fetchone()[0]))
print("Cazde01.des 名称空串 %d 行"
      % c.execute("select count(*) from quota where 文件='Cazde01.des' and ifnull(名称,'')=''").fetchone()[0])
print("phb.des 库级行 %d ｜ 基价全0 行 %d"
      % (c.execute("select count(*) from quota where 文件='phb.des'").fetchone()[0],
         c.execute("select count(*) from quota where 文件='phb.des' and ifnull(基价,0)=0").fetchone()[0]))
c.close()
