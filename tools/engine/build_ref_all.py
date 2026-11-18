# -*- coding: utf-8 -*-
"""把 _tmp\\nas_xlsx 全部计价书的表-09 配对抽出来，建成 bill_quota_ref_all（特征由 13 清单库补）。

不覆盖既有 bill_quota_ref（213 条金样本），只扩新表。
指标：对数、覆盖清单数、可多套法清单数（同一清单 ≥2 个定额子目）。
"""
import os
import sqlite3
import sys

sys.path.insert(0, r"D:\dsh\计价软件")
sys.path.insert(0, r"D:\dsh\计价软件\_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
from tools.engine import extract_nas_pairs as E  # noqa: E402

SRC = r"D:\dsh\计价软件\_tmp\nas_xlsx"
DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"


def main() -> int:
    files = sorted(f for f in os.listdir(SRC) if f.lower().endswith(".xlsx"))
    con = sqlite3.connect(DB)
    cur = con.cursor()
    unit_factor = {}
    for no, u, f in cur.execute("SELECT 编号, 单位, 单位系数 FROM quota"):
        unit_factor.setdefault(no, (u or "", float(f or 1)))
    for no2, u, f in cur.execute("SELECT 编号2, 单位, 单位系数 FROM quota WHERE 编号2 IS NOT NULL"):
        unit_factor.setdefault(no2, (u or "", float(f or 1)))
    std = {}
    for code, feat in cur.execute('SELECT "项目编码","项目特征" FROM std13_bill'):
        key = "".join(ch for ch in str(code or "") if ch.isdigit())[:9]
        if key:
            std.setdefault(key, feat or "")
    cur.execute("DROP TABLE IF EXISTS bill_quota_ref_all")
    cur.execute("""CREATE TABLE bill_quota_ref_all(
      清单编码 TEXT, 项目特征 TEXT, 定额编号 TEXT, 定额名称 TEXT, 含量 REAL, 来源文件 TEXT,
      定额单位 TEXT, 单位系数 REAL, 折算含量 REAL)""")
    seen, rows = set(), []
    books_ok = books_empty = 0
    for fn in files:
        p = os.path.join(SRC, fn)
        try:
            pairs = E.pairs_from_book(p)
        except Exception:
            continue
        if not pairs:
            books_empty += 1
            continue
        books_ok += 1
        for code, quota, qname, qty in pairs:
            key = (code, quota, str(qty))
            if key in seen:
                continue
            seen.add(key)
            digits = "".join(ch for ch in str(code) if ch.isdigit())[:9]
            u, f = unit_factor.get(quota, ("", 1.0))
            rows.append((code, std.get(digits, ""), quota, qname or "", float(qty), fn,
                         u, f, float(qty) * f))
    cur.executemany("INSERT INTO bill_quota_ref_all VALUES (?,?,?,?,?,?,?,?,?)", rows)
    con.commit()
    n = cur.execute("SELECT COUNT(*) FROM bill_quota_ref_all").fetchone()[0]
    bills = cur.execute("SELECT COUNT(DISTINCT 清单编码) FROM bill_quota_ref_all").fetchone()[0]
    withf = cur.execute(
        "SELECT COUNT(*) FROM bill_quota_ref_all WHERE trim(ifnull(项目特征,''))<>''").fetchone()[0]
    multi = cur.execute("""SELECT COUNT(*) FROM (SELECT 清单编码 FROM bill_quota_ref_all
                            GROUP BY 清单编码 HAVING COUNT(DISTINCT 定额编号) >= 2)""").fetchone()[0]
    print(f"书 {len(files)}：有配对 {books_ok}、无 表-09 {books_empty}")
    print(f"bill_quota_ref_all：{n} 对｜清单 {bills} 条｜带特征 {withf} 对｜可多套法清单 {multi} 条")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
