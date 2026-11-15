# -*- coding: utf-8 -*-
import csv, sqlite3, os, json
BASE = r"D:\dsh\计价软件"
f = os.path.join(BASE, r"out\信息价\_gate\覆盖率v3_逐行分解.csv")
with open(f, encoding="utf-8-sig", newline="") as fh:
    r = csv.reader(fh); hdr = next(r)
    rows = [next(r) for _ in range(3)]
print("COLS:", hdr)
for row in rows:
    print(dict(zip(hdr, row)))
db = os.path.join(BASE, r"out\信息价\info_price.sqlite")
print("DB exists:", os.path.exists(db))
c = sqlite3.connect(db)
cur = c.cursor()
cur.execute("select name from sqlite_master where type='table'")
print("TABLES:", cur.fetchall())
for t in ("info_price",):
    try:
        cur.execute(f"pragma table_info({t})")
        print(t, "COLS:", [x[1] for x in cur.fetchall()])
    except Exception as e:
        print(t, "ERR", e)
