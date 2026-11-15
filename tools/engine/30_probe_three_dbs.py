# -*- coding: utf-8 -*-
"""盘点三库：表结构/条数/来源脚本线索，供 out\\数据底座说明.md 落证据。"""
import io
import json
import pathlib
import sqlite3
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
OUT = pathlib.Path(r"D:\dsh\计价软件\out")

for name in ("gld.sqlite", "jiangxi.sqlite", "jiangxi_bq.db"):
    p = OUT / name
    print("=" * 90)
    print(name, p.stat().st_size, "bytes")
    con = sqlite3.connect(str(p))
    cur = con.cursor()
    tabs = [r[0] for r in cur.execute(
        "select name from sqlite_master where type='table' order by name")]
    for t in tabs:
        try:
            n = cur.execute("select count(*) from [%s]" % t).fetchone()[0]
        except Exception as e:
            n = "ERR:%s" % e
        cols = [c[1] for c in cur.execute("pragma table_info([%s])" % t)]
        print("  %-24s rows=%-9s cols=%s" % (t, n, ",".join(cols)))
    con.close()

# 关键互证：清单条数两条路线
print("\n" + "=" * 90)
print("互证 1：清单条数")
con = sqlite3.connect(str(OUT / "gld.sqlite"))
print("  gld.sqlite clause      =", con.execute("select count(*) from clause").fetchone()[0])
con.close()
con = sqlite3.connect(str(OUT / "jiangxi_bq.db"))
tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
for t in tabs:
    if "bq" in t.lower() or "clause" in t.lower() or "清单" in t:
        print("  jiangxi_bq.db %-12s =" % t, con.execute("select count(*) from [%s]" % t).fetchone()[0])
con.close()

# 互证 2：子目条数按来源分册
print("\n" + "=" * 90)
print("互证 2：子目/定额条数")
con = sqlite3.connect(str(OUT / "gld.sqlite"))
print("  gld.sqlite norm_item 总数 =", con.execute("select count(*) from norm_item").fetchone()[0])
for row in con.execute("select book, count(*) from norm_item group by book order by count(*) desc limit 30"):
    print("    %-52s %s" % (row[0], row[1]))
con.close()
con = sqlite3.connect(str(OUT / "jiangxi.sqlite"))
for t in [r[0] for r in con.execute("select name from sqlite_master where type='table'")]:
    try:
        n = con.execute("select count(*) from [%s]" % t).fetchone()[0]
    except Exception:
        continue
    if n > 1000:
        print("  jiangxi.sqlite %-20s = %s" % (t, n))
con.close()
