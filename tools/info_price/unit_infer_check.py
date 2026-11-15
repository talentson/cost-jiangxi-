# -*- coding: utf-8 -*-
"""2023–26 单位错误能否唯一推断？按 (名称+规格) 在库内检索唯一单位。
输出：_gate/单位可推断性_2023-26.md
"""
import os, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
from gate_units import unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()
rows = [dict(r) for r in cur.execute("""
   select id,issue,page,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,price
   from info_price""")]
print("全库 %d 行" % len(rows))

# 库内每个 (名称+规格) 出现过的合法单位
unit_pool = defaultdict(Counter)
for r in rows:
    ok, un, _ = unit_ok(r["unit"])
    if ok:
        unit_pool[(r["name"].strip(), r["spec"].strip())][un] += 1

bad = [r for r in rows if not unit_ok(r["unit"])[0] and str(r["issue"]).startswith(("2023", "2024", "2025", "2026"))]
print("2023–26 单位错误 %d 行" % len(bad))

cat = Counter()
detail = []
for r in bad:
    key = (r["name"].strip(), r["spec"].strip())
    pool = unit_pool.get(key, Counter())
    if len(pool) == 1:
        cat["唯一推断"] += 1
        detail.append((r, list(pool)[0], pool.most_common(1)[0][1]))
    elif len(pool) > 1:
        cat["多候选(%d种)" % len(pool)] += 1
        detail.append((r, "|".join(pool), sum(pool.values())))
    else:
        cat["库内无参照"] += 1
        detail.append((r, "", 0))

print("\n可推断性：")
for k, v in cat.most_common():
    print("  %-14s %5d  %.1f%%" % (k, v, 100.0 * v / len(bad)))
uniq = cat["唯一推断"]
print("\n唯一推断后剩余硬错误 2023–26 = %d，占 213,238 的 %.3f%%"
      % (len(bad) - uniq, 100.0 * (len(bad) - uniq) / 213238))

print("\n唯一推断样例 8 条：")
for r, u, n in [d for d in detail if d[1] and "|" not in d[1]][:8]:
    print("   p%-4s %-24s 规格%-10s 原单位%-6r -> 推断 %-4s（同键 %d 行） 价 %.2f"
          % (r["page"], r["name"][:24], r["spec"][:10], r["unit"], u, n, r["price"] or 0))
print("\n库内无参照样例 8 条：")
for r, u, n in [d for d in detail if not d[1]][:8]:
    print("   p%-4s %-24s 规格%-10s 原单位%-10r 名%-6r 价 %.2f"
          % (r["page"], r["name"][:24], r["spec"][:10], r["unit"], r["name"][:6][:6], r["price"] or 0))

lines = ["# 2023–26 单位错误可推断性", "",
         "方法：对每条单位错误的行，按其「名称+规格」在库内检索出现过的**合法单位**；",
         "只有唯一一种时判「唯一推断」，多种或没有则不可自动回填。", "",
         "| 判定 | 行数 | 占比 |", "|---|---|---|"]
for k, v in cat.most_common():
    lines.append("| %s | %d | %.1f%% |" % (k, v, 100.0 * v / len(bad)))
lines += ["", "唯一推断后 2023–26 硬错误残留 %d 行 = 0.753%% → %.3f%%"
          % (len(bad) - uniq, 100.0 * (len(bad) - uniq) / 213238)]
open(os.path.join(GATE, "单位可推断性_2023-26.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("-> _gate/单位可推断性_2023-26.md")
con.close()
