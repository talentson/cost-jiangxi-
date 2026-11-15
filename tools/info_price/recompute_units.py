# -*- coding: utf-8 -*-
"""单位层重算（可重复执行，幂等）：
  ① 原文单位能被规则识别的 → 用原文，撤掉之前的推断；
  ② 识别不了的 → 若「名称+规格」在全库有唯一合法单位，推断回填（unit_src='推断·同名唯一'）；
  ③ 仍定不了 → unit_norm=NULL，留给硬错误闸门判 UNIT_MISSING/UNRECOGNIZABLE。
同时按 gate_units.CONV 重算 price_norm。
"""
import os, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T
from gate_units import BASE, CONV, unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()
rows = [dict(r) for r in cur.execute("""select id,issue,page,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
        price,ifnull(unit_norm,'') un, ifnull(unit_src,'') src from info_price""")]
print("全库 %d 行" % len(rows))

# ① 原文可识别 → 直接落
ok_rows, bad_rows = [], []
for r in rows:
    ok, un, why = unit_ok(r["unit"])
    (ok_rows if ok else bad_rows).append((r, un, why))
print("原文可识别 %d 行；不可识别 %d 行" % (len(ok_rows), len(bad_rows)))

upd = []
revoked = 0
for r, un, _ in ok_rows:
    if r["src"].startswith("推断"):
        revoked += 1
    norm, k = CONV.get(un, (un, 1.0))
    pn = round(r["price"] * k, 6) if r["price"] else None
    upd.append((un, "" if not r["src"].startswith("推断") else "OCR原图", 0, pn, r["id"]))
print("撤销错误推断 %d 行（原文其实能识别，例：套.天 被推成 t）" % revoked)

# ② 不可识别的 → 唯一推断
pool = defaultdict(Counter)
for r, un, _ in ok_rows:
    pool[(r["name"].strip(), r["spec"].strip())][un] += 1
inf = 0
for r, _, why in bad_rows:
    cand = pool.get((r["name"].strip(), r["spec"].strip()), Counter())
    if len(cand) == 1:
        un = list(cand)[0]
        norm, k = CONV.get(un, (un, 1.0))
        pn = round(r["price"] * k, 6) if r["price"] else None
        upd.append((un, "推断·同名唯一", 1, pn, r["id"]))
        inf += 1
    else:
        upd.append((None, r["src"] if r["src"].startswith("推断") else "", 0, None, r["id"]))

cur.executemany("""update info_price set unit_norm=?, unit_src=?, unit_fix=?, price_norm=? where id=?""", upd)
con.commit()
print("唯一推断回填 %d 行；仍无单位 %d 行" % (inf, len(bad_rows) - inf))
print("  推断分布：", dict(Counter(u[0] for u in upd if u[1] == "推断·同名唯一")))
con.close()
