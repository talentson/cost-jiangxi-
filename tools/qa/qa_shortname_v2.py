# -*- coding: utf-8 -*-
"""按修正后四类重算短名假匹配：② endswith 整词；③ info_name 后紧接规格。只读。"""
import sqlite3, re, collections
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
POOL = r"D:\dsh\计价软件\out\信息价\_gate\pool_level_map_v3.csv"
import csv
con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\","/"), uri=True)
# 池表在 gld.sqlite / 信息价库？先探
def cols(t):
    try: return [r[1] for r in con.execute(f"PRAGMA table_info({t})")]
    except Exception as e: return []
tabs=[r[0] for r in con.execute("select name from sqlite_master where type='table'")]
print("info_price tables:", tabs[:20])
