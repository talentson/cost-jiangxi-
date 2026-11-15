# -*- coding: utf-8 -*-
"""L5 十页逐页回核：映射表判定的「某市新增地材表」与库内 city 是否一致。

只读。用于断言 ⑪ 第二维的全量版本（不只我手工核过的 4 页）。
"""
import csv
import io
import os
import sqlite3
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MAP = os.path.join(WS, "out", "信息价", "_gate", "L3L4_列名城市映射_v4.csv")
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", default=MAP)
    a = ap.parse_args()
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    with io.open(a.map, encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    # v4 起以「页版式 + 判定v3」为准；v2 无页版式列时退回判定v2
    key = "判定v3" if "判定v3" in rows[0] else "判定v2"
    l5 = [r for r in rows if (r.get(key) or "").startswith("L5")]
    print("L5 页数 = %d" % len(l5))
    ok = bad = 0
    for r in l5:
        city = r[key][2:].replace("市新增地材表", "")
        page = str(r["页"])
        q = con.execute(
            "select city, price_scope, count(*) from info_price"
            " where issue='2021-06' and page=? group by 1,2", (page,)).fetchall()
        cities = {x[0] for x in q}
        match = len(cities) == 1 and city in cities
        ok += 1 if match else 0
        bad += 0 if match else 1
        print("p%-4s 判定=%-4s 库内=%s  %s"
              % (page, city, "；".join("%s/%s×%d" % (a, b, n) for a, b, n in q),
                 "OK" if match else "← 不符"))
    con.close()
    print("\nL5 全核：一致 %d / 不符 %d" % (ok, bad))
    print("L5_CITY_CHECK=%s" % ("PASS" if not bad else "FAIL"))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
