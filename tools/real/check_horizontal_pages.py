# -*- coding: utf-8 -*-
"""横版多市页（p59–p69）在 v2 映射表里的判定，与库内城市数对照（只读）。"""
import csv
import io
import os
import sqlite3
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MAP = os.path.join(WS, "out", "信息价", "_gate", "L3L4_列名城市映射_v4.csv")
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")


def main():
    rows = list(csv.DictReader(io.open(MAP, encoding="utf-8-sig")))
    byp = {str(r["页"]): r for r in rows}
    key = "判定v3" if "判定v3" in rows[0] else "判定v2"
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    print("%-5s %-12s %-14s %-8s %s"
          % ("页", key, "页版式", "设区市数", "库内城市数(去全省/待核实)"))
    multi = 0
    horiz = 0
    for pg in range(59, 70):
        r = byp.get(str(pg))
        n = con.execute(
            "select count(distinct city) from info_price"
            " where issue='2021-06' and page=?"
            "   and city not in ('全省','分市·待核实','')", (pg,)).fetchone()[0]
        multi += 1 if n > 1 else 0
        layout = (r.get("页版式") if r else "") or "-"
        horiz += 1 if layout == "横版多市对照" else 0
        print("p%-4d %-12s %-14s %-8s %d"
              % (pg, (r.get(key) if r else "未覆盖"), layout,
                 (r.get("设区市数") if r else "-"), n))
    con.close()
    print("\np59–p69：库内多城市的页 = %d/11；v4 判「横版多市对照」= %d/11"
          % (multi, horiz))
    print("HORIZONTAL_CHECK=%s" % ("PASS" if multi == 11 and horiz == 11 else "FAIL"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
