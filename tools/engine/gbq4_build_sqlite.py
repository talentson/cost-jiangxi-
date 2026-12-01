# -*- coding: utf-8 -*-
"""把 GBQ4 导出结果装配成可查询的 sqlite 库，并按册拆出可直接用 Excel 打开的 CSV。"""
from __future__ import annotations

import csv
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

OUT = r"D:\dsh\计价软件\out"
DB = os.path.join(OUT, "gbq4_library.sqlite")
SPLIT = os.path.join(OUT, "消耗量按册")
FINAL = os.path.join(OUT, "gbq4_quota_consum_final.csv")
RES = os.path.join(OUT, "gbq4_resources.csv")
BILL = os.path.join(OUT, "gbq4_bill_items.csv")

if os.path.exists(DB):
    os.remove(DB)
con = sqlite3.connect(DB)
cur = con.cursor()
cur.executescript("""
PRAGMA journal_mode=OFF;
PRAGMA synchronous=OFF;
PRAGMA temp_store=MEMORY;
PRAGMA cache_size=-200000;
DROP TABLE IF EXISTS quota_consum;
DROP TABLE IF EXISTS resources;
DROP TABLE IF EXISTS bill_item;
DROP TABLE IF EXISTS book_index;
CREATE TABLE quota_consum(
  book TEXT, code TEXT, name TEXT, unit TEXT, base_price REAL,
  res_id INTEGER, res_code TEXT, res_name TEXT, res_unit TEXT,
  price REAL, qty REAL, cat INTEGER);
CREATE TABLE resources(
  book TEXT, res_id INTEGER, res_code TEXT, name TEXT, unit TEXT, price REAL);
CREATE TABLE bill_item(
  lib TEXT, code TEXT, name TEXT, unit TEXT, rule TEXT, features TEXT, works TEXT);
CREATE TABLE book_index(
  book TEXT, items INTEGER, rows INTEGER);
""")

os.makedirs(SPLIT, exist_ok=True)
handles, writers, counters, items = {}, {}, {}, {}
pat = re.compile(r'[\\/:*?"<>|]')


def safe(s: str) -> str:
    return pat.sub("_", s).strip()


with open(FINAL, encoding="utf-8-sig") as f:
    rd = csv.reader(f)
    hdr = next(rd)
    batch = []
    for r in rd:
        book = r[0]
        batch.append((book, r[1], r[2], r[3], float(r[4] or 0) if r[4] else None,
                      int(r[5]), r[6], r[7], r[8],
                      float(r[9]) if r[9] else None, float(r[10]) if r[10] else None,
                      int(r[11]) if len(r) > 11 and r[11] else None))
        counters[book] = counters.get(book, 0) + 1
        items.setdefault(book, set()).add(r[1])
        if book not in writers:
            fp = os.path.join(SPLIT, safe(book) + ".csv")
            fh = open(fp, "w", newline="", encoding="utf-8-sig")
            w = csv.writer(fh)
            w.writerow(hdr)
            handles[book] = fh
            writers[book] = w
        writers[book].writerow(r)
        if len(batch) >= 5000:
            cur.executemany("INSERT INTO quota_consum VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", batch)
            batch.clear()
    if batch:
        cur.executemany("INSERT INTO quota_consum VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", batch)
    con.commit()
print("消耗量入表完成，册数", len(counters))
for fh in handles.values():
    fh.close()

for book, n in counters.items():
    cur.execute("INSERT INTO book_index VALUES(?,?,?)", (book, len(items[book]), n))

with open(RES, encoding="utf-8-sig") as f:
    rd = csv.reader(f); next(rd)
    cur.executemany("INSERT INTO resources VALUES(?,?,?,?,?,?)",
                    [(r[0], int(r[1]), r[2], r[3], r[4],
                      float(r[5]) if r[5] else None) for r in rd])

with open(BILL, encoding="utf-8-sig") as f:
    rd = csv.reader(f); next(rd)
    cur.executemany("INSERT INTO bill_item VALUES(?,?,?,?,?,?,?)", list(rd))

FEES = os.path.join(OUT, "gbq4_quota_fees.csv")
if os.path.exists(FEES):
    cur.execute("""CREATE TABLE IF NOT EXISTS quota_fee(
      book TEXT, code TEXT, name TEXT, unit TEXT, base_price REAL,
      labor REAL, material REAL, machine REAL, total REAL, diff REAL, closed INTEGER)""")
    with open(FEES, encoding="utf-8-sig") as f:
        rd = csv.reader(f); next(rd)
        buf = []
        for r in rd:
            buf.append((r[0], r[1], r[2], r[3],
                        float(r[4]) if r[4] else None,
                        float(r[5]) if r[5] else None,
                        float(r[6]) if r[6] else None,
                        float(r[7]) if r[7] else None,
                        float(r[8]) if r[8] else None,
                        float(r[9]) if r[9] else None,
                        1 if r[10] == "是" else 0))
            if len(buf) >= 5000:
                cur.executemany("INSERT INTO quota_fee VALUES(?,?,?,?,?,?,?,?,?,?,?)", buf)
                buf.clear()
        if buf:
            cur.executemany("INSERT INTO quota_fee VALUES(?,?,?,?,?,?,?,?,?,?,?)", buf)
    cur.execute("CREATE INDEX IF NOT EXISTS ix_fee_book_code ON quota_fee(book, code)")

cur.execute("CREATE INDEX ix_qc_book_code ON quota_consum(book, code)")
cur.execute("CREATE INDEX ix_qc_res ON quota_consum(res_id)")
cur.execute("CREATE INDEX ix_res ON resources(book, res_id)")
cur.execute("CREATE INDEX ix_bill ON bill_item(code)")
con.commit()

for t in ("quota_consum", "resources", "bill_item", "book_index", "quota_fee"):
    n = cur.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]
    print("  %-14s %d" % (t, n))
con.close()
print("库大小 %.1f MB" % (os.path.getsize(DB) / 1048576))
print("按册 CSV 输出至", SPLIT, "共", len(counters), "个")
