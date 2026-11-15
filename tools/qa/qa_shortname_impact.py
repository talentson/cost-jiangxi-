# -*- coding: utf-8 -*-
"""13 路材料编码 ∩ 短名假匹配清单：给出「覆盖率至少被污染多少行」的下界。

不能算出剔除后的 city_hit/province_hit（缺 13 路逐行匹配明细），
但能算出：13 本工程实际用到的材料编码里，有多少条在短名清单中被判「短名假匹配」。
这是污染面的**下界**，不是修正后的覆盖率。
"""
import csv
import io
import os
import sqlite3
from collections import Counter

WS = r"D:\dsh\计价软件"
SHORT = os.path.join(WS, "out", "信息价", "_gate", "短名假匹配_清单.csv")
REAL = os.path.join(WS, "out", "projects", "real")

bad, legal = {}, {}
for r in csv.DictReader(io.open(SHORT, encoding="utf-8-sig", newline="")):
    code = (r.get("member_code") or "").strip()
    j = (r.get("判定") or "").strip()
    (bad if j == "短名假匹配" else legal)[code] = (r.get("info_name"), r.get("city"), r.get("price"))

print("短名清单：短名假匹配 %d 个编码，合法 %d 个" % (len(bad), len(legal)))
tot_rows = Counter()
for name in sorted(os.listdir(REAL)):
    db = os.path.join(REAL, name, "project.db")
    if not name.startswith("白改黑-") or not os.path.exists(db):
        continue
    road = name.split("-", 1)[1]
    c = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    rows = c.execute("select code,name,ver from resource_version").fetchall()
    c.close()
    cb = Counter(); cl = Counter()
    for code, nm, ver in rows:
        k = (code or "").strip()
        if k in bad:
            cb[ver] += 1
        elif k in legal:
            cl[ver] += 1
    if cb or cl:
        tot_rows.update(cb)
        print("%-12s 短名假匹配 %3d 行（%s）  合法短名 %3d 行"
              % (road, sum(cb.values()), dict(cb), sum(cl.values())))
print("\n13 路合计（按 resource_version 行计）：短名假匹配 %d 行，分布 %s"
      % (sum(tot_rows.values()), dict(tot_rows)))
