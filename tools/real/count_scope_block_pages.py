# -*- coding: utf-8 -*-
"""清点 p24 / p70 / p191 三页在库内的真实分布（只读），用于对齐 86 / 70 / 62 / 53 四个数。"""
import os
import sqlite3
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")


def main():
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    print("%-5s %-6s %-8s %-10s %-18s %s"
          % ("页", "行数", "usable=1", "非PROVINCE", "city", "price_scope"))
    tot = {"rows": 0, "us": 0, "notprov": 0}
    for pg in ("24", "70", "191", "26"):
        q = con.execute(
            "select city, price_scope, count(*), sum(case when usable=1 then 1 else 0 end)"
            " from info_price where issue='2021-06' and page=? group by 1,2", (pg,)).fetchall()
        if not q:
            print("p%-4s 无行" % pg)
            continue
        rows = sum(x[2] for x in q)
        us = sum(x[3] or 0 for x in q)
        notprov = sum(x[2] for x in q if not str(x[1]).startswith("PROVINCE"))
        tot["rows"] += rows
        tot["us"] += us
        tot["notprov"] += notprov
        for i, (city, ps, n, u) in enumerate(q):
            print("%-5s %-6s %-8s %-10s %-18s %s"
                  % ("p" + pg if i == 0 else "", n if i == 0 else "",
                     u if i == 0 else "", ("" if i else notprov),
                     city, ps))
    print("\n四页合计：行 %d ｜ usable=1 %d ｜ 非 PROVINCE %d"
          % (tot["rows"], tot["us"], tot["notprov"]))
    print("注：p26 属机械台班（同 p24），单列以便看清“非材料”那批")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
