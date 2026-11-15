# -*- coding: utf-8 -*-
"""配比材料名称入库（820 行 / 13 册）。组成与单价在加密 GSP → 一律标待核实；
配比编码按册不同（房建 SSPBxx、人防 PBxxx），必须带 quota_book_id。

同时把 quota_conversion 的 link_status 统一标「待核实」并回填 quota_book_id
（数据侧 2026-11-07 实测：换算→定额关联键明文层未通，17 册交集 0）。

复现：& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\54_seed_mix_material.py
"""
import csv
import io
import sqlite3
import sys
import pathlib

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(__file__).resolve().parent.parent.parent
V2 = BASE / "out" / "engine" / "jx_v2.sqlite"
MIX = BASE / "out" / "配比材料清单.csv"


def main():
    con = sqlite3.connect(str(V2))
    # 换算表：回填按册挂接 + 统一链接状态
    qb = {r[0]: r[1] for r in con.execute("select book,id from quota_book")}
    n_conv = 0
    for book, bid in qb.items():
        n_conv += con.execute("update quota_conversion set quota_book_id=? where book=?",
                              (bid, book)).rowcount
    con.execute("update quota_conversion set link_status='待核实（换算→定额关联键明文层未通）' "
                "where link_status is null or link_status=''")
    # 配比材料
    n = 0
    if MIX.exists():
        for r in csv.DictReader(open(MIX, encoding="utf-8-sig")):
            con.execute(
                "insert or ignore into mix_material_name(quota_book_id,book,code,name,kind,unit,"
                "composition,unit_price,status,src) values(?,?,?,?,?,?,?,?,?,?)",
                (qb.get(r["分册"]), r["分册"], r["材料编码"], r["名称"], r["类型"], r["单位"],
                 r.get("组成") or "待核实（加密层）", r.get("单价") or "待核实（加密层）",
                 "仅名称·缺组成与单价", "out\\配比材料清单.csv"))
            n += 1
    con.commit()
    print("quota_conversion 回填按册:", n_conv,
          " 链接状态:", dict(con.execute("select link_status,count(*) from quota_conversion group by 1")))
    print("mix_material_name:", con.execute("select count(*) from mix_material_name").fetchone()[0],
          "（本次尝试", n, "）")
    print("按册分布:", dict(con.execute("select count(*),0 from mix_material_name")) and
          dict(con.execute("select book,count(*) from mix_material_name group by 1")))
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
