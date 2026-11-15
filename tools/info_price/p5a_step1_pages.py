# -*- coding: utf-8 -*-
"""P5-a 第 1 步：2021-06「单位空」125 行按页归位，标出 p58/p104/p123 各多少行。"""
import sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
rows = [dict(r) for r in c.execute("""select page,name,ifnull(unit,'') unit,hard_error
        from info_price where issue='2021-06' and ifnull(hard_error,'') like '%H3_UNIT_MISSING%'""")]
c.close()
byp = Counter(r["page"] for r in rows)
print("2021-06 单位空（H3_UNIT_MISSING）共 %d 行，分布 %d 页" % (len(rows), len(byp)))
for p, n in sorted(byp.items(), key=lambda kv: -kv[1]):
    tag = "★分县市/专刊/新增地材（P5-a）" if p in (58, 104, 123) else ""
    print("   p%-4s %3d 行 %s" % (p, n, tag))
three = sum(n for p, n in byp.items() if p in (58, 104, 123))
print("\n三页合计 %d 行（占单位空 %.1f%%）；其余 %d 页 %d 行"
      % (three, 100.0 * three / len(rows), len(byp) - 3, len(rows) - three))
