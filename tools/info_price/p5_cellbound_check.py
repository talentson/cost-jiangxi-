# -*- coding: utf-8 -*-
"""cell-bound 取词的冲突率：库内已有可识别单位的行，带内取词是否与之一致。"""
import csv, sqlite3, sys
from collections import Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
from gate_units import unit_ok

GATE = r"D:\dsh\计价软件\out\信息价\_gate"
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
db = {r["id"]: dict(r) for r in con.execute("""select id,ifnull(unit,'') unit,ifnull(spec,'') spec,
        hard_error from info_price""")}
con.close()
recs = [r for r in csv.DictReader(open(GATE + r"\p5_cellbound.csv", encoding="utf-8-sig"))
        if r["判定"] == "可用"]
same = diff = nobase = 0
diffs = []
for r in recs:
    d = db[int(r["id"])]
    ok, un, _ = unit_ok(d["unit"]) if d["unit"] else (False, "", "")
    got = unit_ok(r["取到"])[1]
    if not ok:
        nobase += 1
        continue
    if un == got:
        same += 1
    else:
        diff += 1
        diffs.append((r["id"], r["页"], r["名称"][:14], d["unit"], r["取到"]))
print("可用 %d 行：库内已有单位 %d（一致 %d / 冲突 %d）、库内无单位 %d"
      % (len(recs), same + diff, same, diff, nobase))
print("冲突率（按可比）= %.1f%%（门槛 <5%%）" % (100.0 * diff / max(1, same + diff)))
for x in diffs[:6]:
    print("   %s p%-4s %-14s 库内%-6r 带内%r" % x)
print("\n后 133 行（非 H3 专属）判定：",
      dict(Counter(r["判定"] for r in csv.DictReader(open(GATE + r"\p5_cellbound.csv", encoding="utf-8-sig")))))
