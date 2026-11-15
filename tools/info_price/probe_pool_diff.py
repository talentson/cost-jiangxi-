# -*- coding: utf-8 -*-
"""探针：2021-06 景德镇 216 行，找出「176 那份口径」的判别条件。只读。"""
import sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
rows = [dict(r) for r in c.execute("""select * from info_price
        where issue='2021-06' and city='景德镇' order by page, id""")]
print("现库 city='景德镇' 2021-06：%d 行，不可用 %d"
      % (len(rows), sum(1 for r in rows if r["usable"] == 0)))

for col in ("city_parent", "price_scope", "level", "unit_status", "review_flag",
            "seq_status", "struct_suspect", "cross_city_flag", "conflict_flag",
            "match_suspect", "price_src", "unit_src", "city_fix_note", "hard_error",
            "suspect_reason", "quarantine_reason"):
    vals = Counter((str(r[col]) if r[col] is not None else "(NULL)") for r in rows)
    if len(vals) <= 8:
        print("  %-16s %s" % (col, dict(vals)))
    else:
        print("  %-16s %d 种取值，前5 %s" % (col, len(vals), vals.most_common(5)))

print("\n== 候选筛选条件 → 行数/不可用（目标 176/10）==")
tests = {
    "city only": "1=1",
    "city_parent 为空": "ifnull(city_parent,'')=''",
    "city_parent 非空": "ifnull(city_parent,'')<>''",
    "level=1": "level=1",
    "level=2": "level=2",
    "price_scope=CITY_市本级": "price_scope='CITY_市本级'",
    "seq 非空": "ifnull(seq,'')<>''",
    "有 page": "page>0",
    "page<=70": "page<=70",
    "page>=55": "page>=55",
    "id<某阈值": "id < (select min(id) from info_price where issue='2021-06' and city='景德镇')",
}
for k, w in tests.items():
    q = c.execute("""select count(*), sum(case when usable=0 then 1 else 0 end)
                     from info_price where issue='2021-06' and city='景德镇' and %s""" % w).fetchone()
    print("  %-22s %3d 行 / 不可用 %2d" % (k, q[0], q[1] or 0))

print("\n== 页分布 ==")
pg = Counter(r["page"] for r in rows)
print("  ", sorted(pg.items()))
print("\n== id 区间与连续性 ==")
ids = sorted(r["id"] for r in rows)
print("  min %d max %d 相邻差>1 的断点数 %d" % (ids[0], ids[-1],
      sum(1 for a, b in zip(ids, ids[1:]) if b - a > 1)))
c.close()
