# -*- coding: utf-8 -*-
"""2021-06「单位空」按页归位（区分纯 H3_UNIT_MISSING 与组合行）。"""
import sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
pure = Counter(); comb = Counter()
for page, he in c.execute("""select page, ifnull(hard_error,'') from info_price
        where issue='2021-06' and ifnull(hard_error,'') like '%H3_UNIT_MISSING%'"""):
    (pure if he.strip() == "H3_UNIT_MISSING" else comb)[page] += 1
c.close()
P = (58, 104, 123)
print("纯 H3_UNIT_MISSING：%d 行" % sum(pure.values()))
for p in P:
    print("   p%-4s %d 行" % (p, pure[p]))
print("   三页合计 %d（占 %.1f%%）；其余 %d 页 %d 行"
      % (sum(pure[p] for p in P), 100.0 * sum(pure[p] for p in P) / sum(pure.values()),
         len(pure) - 3, sum(pure.values()) - sum(pure[p] for p in P)))
print("\n组合行（含 H3_UNIT_MISSING 且另有码）：%d 行，分布 %s" % (sum(comb.values()), dict(comb)))
print("   其中三页：%s" % {p: comb[p] for p in P})
