# -*- coding: utf-8 -*-
"""把数据侧「跨套对照」CSV 灌进 schema_v2 的对照视图表（只对照、不出价差）。

源：out\\跨套对照_同编号明细.csv（17,538 行）、out\\跨套对照_册级统计.csv（2 行）
目标：out\\engine\\jx_v2.sqlite 的 cross_vendor_match / cross_vendor_book_stat

复现：& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\53_seed_cross_vendor.py
"""
import csv
import io
import sqlite3
import sys
import pathlib

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(__file__).resolve().parent.parent.parent
V2 = BASE / "out" / "engine" / "jx_v2.sqlite"
DETAIL = BASE / "out" / "跨套对照_同编号明细.csv"
STAT = BASE / "out" / "跨套对照_册级统计.csv"
DISCLAIMER = "跨套对照；广联达基价不在明文，价差不可算，不作取价依据"

CREATE = """
CREATE TABLE IF NOT EXISTS cross_vendor_match (
  id INTEGER PRIMARY KEY, sjms_lib TEXT, gld_book TEXT, code TEXT,
  gld_name TEXT, sjms_name TEXT, name_norm_equal TEXT, sjms_unit TEXT,
  sjms_base_price NUMERIC, sjms_labor NUMERIC, sjms_material NUMERIC,
  sjms_machine NUMERIC, disclaimer TEXT, UNIQUE(sjms_lib, code));
CREATE TABLE IF NOT EXISTS cross_vendor_book_stat (
  id INTEGER PRIMARY KEY, sjms_lib TEXT, gld_book TEXT, gld_count INTEGER,
  same_code INTEGER, same_code_rate TEXT, name_equal INTEGER, name_equal_rate TEXT,
  sjms_has_price INTEGER, base_min NUMERIC, base_median NUMERIC, base_max NUMERIC,
  disclaimer TEXT);
CREATE INDEX IF NOT EXISTS ix_cross_code ON cross_vendor_match(code);
"""


def f(x):
    try:
        return float(str(x).replace(",", "")) if x not in (None, "") else None
    except Exception:
        return None


def i(x):
    try:
        return int(float(str(x).replace(",", ""))) if x not in (None, "") else None
    except Exception:
        return None


def main():
    con = sqlite3.connect(str(V2))
    con.executescript(CREATE)
    n = 0
    if DETAIL.exists():
        for r in csv.DictReader(open(DETAIL, encoding="utf-8-sig")):
            con.execute(
                "insert or ignore into cross_vendor_match(sjms_lib,gld_book,code,gld_name,sjms_name,"
                "name_norm_equal,sjms_unit,sjms_base_price,sjms_labor,sjms_material,sjms_machine,disclaimer)"
                " values(?,?,?,?,?,?,?,?,?,?,?,?)",
                (r["sjms库"], r["广联达分册"], r["编号"], r["广联达名称"], r["sjms名称"],
                 r["归一化名称一致"], r["sjms单位"], f(r["sjms基价"]), f(r["sjms人工"]),
                 f(r["sjms材料"]), f(r["sjms机械"]), DISCLAIMER))
            n += 1
    m = 0
    if STAT.exists():
        for r in csv.DictReader(open(STAT, encoding="utf-8-sig")):
            con.execute(
                "insert or ignore into cross_vendor_book_stat(sjms_lib,gld_book,gld_count,same_code,"
                "same_code_rate,name_equal,name_equal_rate,sjms_has_price,base_min,base_median,"
                "base_max,disclaimer) values(?,?,?,?,?,?,?,?,?,?,?,?)",
                (r["sjms库"], r["广联达分册"], i(r["广联达条数"]), i(r["同编号"]),
                 r["同编号率"], i(r["归一化名称一致"]), r["名称一致率"], i(r["sjms有基价"]),
                 f(r["基价最小"]), f(r["基价中位"]), f(r["基价最大"]), r["口径声明"]))
            m += 1
    con.commit()
    print("cross_vendor_match:", con.execute("select count(*) from cross_vendor_match").fetchone()[0],
          " cross_vendor_book_stat:", con.execute("select count(*) from cross_vendor_book_stat").fetchone()[0])
    for row in con.execute("select sjms_lib,count(*),sum(case when name_norm_equal='是' then 1 else 0 end)"
                           " from cross_vendor_match group by 1"):
        print("  ", row)
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
