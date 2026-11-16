# -*- coding: utf-8 -*-
"""查 A6-29 / A6-157 在 std_conv_struct 里的真实换算规则（只读 gld.sqlite）。"""
import os
import sqlite3
import sys

GLD = os.path.join(r"D:\dsh\计价软件", "out", "gld.sqlite")
con = sqlite3.connect("file:%s?mode=ro" % GLD.replace("\\", "/"), uri=True)
con.row_factory = sqlite3.Row
print("std_conv_struct 列：%s" % [d[1] for d in con.execute("pragma table_info(std_conv_struct)")])
for code in ("A6-29", "A6-157"):
    print("=" * 78)
    nis = con.execute("select series,book,rec_id,code,name from norm_item "
                      "where code=? limit 10", (code,)).fetchall()
    print("%s 命中 norm_item：%d" % (code, len(nis)))
    for ni in nis:
        print("  %s | %s | rec_id=%s | %s | %s" %
              (ni["series"], ni["book"], ni["rec_id"], ni["code"], ni["name"]))
        rs = con.execute(
            "select * from std_conv_struct where series=? and book=? and rec_id=?",
            (ni["series"], ni["book"], ni["rec_id"])).fetchall()
        print("   → std_conv_struct 命中 %d 条" % len(rs))
        for r in rs[:12]:
            print("     uid/cv=%s target=%s coef=%s base=%s conv=%s"
                  % (r["cv_id"] if "cv_id" in r.keys() else r.get("uid"),
                     r["target"], r["coef"], r["base_name"], r["conv_name"]))
con.close()
print("=" * 78)
print("CONV_RULES_DONE")
