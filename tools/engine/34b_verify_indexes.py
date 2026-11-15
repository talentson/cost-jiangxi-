# -*- coding: utf-8 -*-
"""复核数据侧重建后的 gld.sqlite 索引与查询计划（05 §9 性能纪律的验收脚本）。

只读。复现：& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\34b_verify_indexes.py
"""
import io
import sqlite3
import sys
import time
import pathlib

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
DB = pathlib.Path(r"D:\dsh\计价软件\out\gld.sqlite")


def main():
    print("DB", DB, DB.stat().st_size, "bytes")
    con = sqlite3.connect(str(DB))
    cur = con.cursor()
    idx = list(cur.execute(
        "select name,tbl_name,sql from sqlite_master where type='index' and name not like 'sqlite_%' order by tbl_name,name"))
    print("索引数:", len(idx))
    for name, tbl, sql in idx:
        print("  %-24s on %-12s %s" % (name, tbl, (sql or "")[:90]))
    print("\n查询计划实测:")
    queries = [
        ("norm_item.code", "select count(*) from norm_item where code=?", ("1-1",)),
        ("norm_item.book", "select count(*) from norm_item where book=?", ("x",)),
        ("norm_item+book code", "select count(*) from norm_item where series=? and book=? and code=?",
         ("", "x", "1-1")),
        ("material.code", "select count(*) from material where code=?", ("x",)),
        ("clause.code", "select count(*) from clause where code=?", ("x",)),
    ]
    for label, q, args in queries:
        plan = [r[-1] for r in cur.execute("explain query plan " + q, args)]
        print("  %-20s -> %s" % (label, plan))
    t0 = time.time()
    for _ in range(50):
        cur.execute("select count(*) from norm_item where code=?", ("1-1",)).fetchone()
    print("\n50 次按 code 查询: 平均 %.3f ms/次" % ((time.time() - t0) / 50 * 1000))
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
