# -*- coding: utf-8 -*-
"""把《江西省材料价格参考信息》解析 CSV 建成 SQLite 库。

用法：
  python build_info_db.py --csv-dir out\信息价\csv --db out\信息价\info_price.sqlite

表：
  info_issue(期号 TEXT PK, 年, 月, 行数, 文件)
  info_price(id, 期号, 年, 月, 页码, 序号, 材料名称, 规格型号, 单位, 城市, 价格 REAL, 税率, 来源PDF)
索引：材料名称、期号+材料名称、城市。
"""
import argparse
import csv
import glob
import os
import sqlite3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv-dir", required=True)
    ap.add_argument("--db", required=True)
    args = ap.parse_args()
    os.makedirs(os.path.dirname(args.db) or ".", exist_ok=True)
    if os.path.exists(args.db):
        os.remove(args.db)
    con = sqlite3.connect(args.db)
    cur = con.cursor()
    cur.executescript("""
    pragma journal_mode=off;
    create table info_issue(
        issue text primary key, year text, month text, rows integer, file text);
    create table info_price(
        id integer primary key autoincrement,
        issue text, year text, month text, page integer, seq text,
        name text, spec text, unit text, city text, price real, tax text, src_pdf text);
    """)
    total = 0
    issues = 0
    for p in sorted(glob.glob(os.path.join(args.csv_dir, "*.csv"))):
        issue = os.path.basename(p)[:-4]
        rows = 0
        with open(p, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                try:
                    price = float(r["价格"]) if r.get("价格") else None
                except ValueError:
                    price = None
                cur.execute(
                    "insert into info_price(issue,year,month,page,seq,name,spec,unit,city,price,tax,src_pdf)"
                    " values(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (issue, r.get("年", ""), r.get("月", ""), int(r.get("页码") or 0),
                     r.get("序号", ""), r.get("材料名称", ""), r.get("规格型号", ""),
                     r.get("单位", ""), r.get("城市", ""), price, r.get("税率", ""),
                     r.get("来源PDF", "")))
                rows += 1
        cur.execute("insert into info_issue(issue,year,month,rows,file) values(?,?,?,?,?)",
                    (issue, issue[:4], issue[5:7], rows, os.path.basename(p)))
        total += rows
        issues += 1
    cur.executescript("""
    create index idx_price_name on info_price(name);
    create index idx_price_issue_name on info_price(issue,name);
    create index idx_price_city on info_price(city);
    create index idx_price_name_spec on info_price(name,spec);
    """)
    con.commit()
    print(f"ISSUES={issues} ROWS={total}")
    for r in cur.execute("select count(distinct name), count(distinct name||'|'||spec||'|'||unit) from info_price"):
        print("DISTINCT name / name|spec|unit =", r)
    for r in cur.execute("select min(issue), max(issue), count(distinct city) from info_price"):
        print("ISSUE RANGE / CITIES =", r)
    con.close()


if __name__ == "__main__":
    main()
