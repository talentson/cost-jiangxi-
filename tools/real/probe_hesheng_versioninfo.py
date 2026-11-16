# -*- coding: utf-8 -*-
"""核合盛路：version_info 的 v1/v2 与 project_summary 的 规费/税金 为何不等（只读）。

要点：先看两张表的原始形状与来源列，再看两套数的关系能不能用「送审 vs 审定」解释。
"""
import os
import sqlite3
import sys
from decimal import Decimal

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "project.db")


def D(x):
    if x is None:
        return None
    s = str(x).strip().replace(",", "")
    return None if s in ("", "None", "null") else Decimal(s)


con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
con.row_factory = sqlite3.Row
tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
print("表：%s" % tabs)

for t in ("version_info", "project_summary"):
    print("=" * 78)
    if t not in tabs:
        print("%s：表不存在" % t)
        continue
    print("%s 列：%s" % (t, [d[1] for d in con.execute("pragma table_info(%s)" % t)]))
    for r in con.execute("select * from %s" % t):
        print("  %s" % {k: r[k] for k in r.keys()})

print("=" * 78)
print("关系核：两份数能不能用「送审 vs 审定」解释")
vi = {}
if "version_info" in tabs:
    for r in con.execute("select * from version_info"):
        vi[r["version"]] = r
ps = {}
for r in con.execute("select * from project_summary"):
    ps.setdefault(str(r[0]), dict(r))
print("  version_info 版本：%s" % list(vi))
print("  project_summary 行数：%d" % len(ps))
con.close()
print("SUM_DONE")
