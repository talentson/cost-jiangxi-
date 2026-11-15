# -*- coding: utf-8 -*-
"""把 info_meta 的两条旧值刷新为终值（与事实表 §2.1/§2.2 一致）。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
cur = c.cursor()
for k, v in (
    ("quarantined_rows", "unusable 10,903 行（4.016%）= 六项 8,599 + 注记误取 2,305 − 重叠 1；"
                         "六项 = 硬错误 2,930 + 单位缺失 1,713 + 单位错写 319 + 序号连带 346 + 城市未知 3,291 + 无因 0"),
    ("hard_error_rows", "准入分子 2,930（H1/H2/H3）；`hard_error` 字段非空 5,234 = 2,930 + 2,305 − 1，"
                        "5,234 不是准入分子；未处置硬错误 0"),
):
    cur.execute("insert or replace into info_meta(key,value) values(?,?)", (k, v))
c.commit()
for k in ("quarantined_rows", "hard_error_rows"):
    print("  %-18s %s" % (k, cur.execute("select value from info_meta where key=?", (k,)).fetchone()[0]))
c.close()
