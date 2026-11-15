# -*- coding: utf-8 -*-
"""spec 结构治理（地基工程）：把「多规格压成一个 spec 串」「同键多价」「空 spec 多档」标出来。

原则（Chief 2026-11-13）：拆不出「行↔规格」对应关系的，标 spec_key=NULL + struct_suspect=1，
**不许猜**。本机库内没有价格单元格的列坐标，故本轮只做「识别+隔离+登记候选规格」，
不做行级拆分；拆分需要回原表列头（下一轮）。

新增列：
  spec_key        TEXT  可确定的规格标识；不可确定 → NULL
  struct_suspect  INT   1 = 结构可疑（不参与横向离群判定）
  spec_candidates TEXT  从合并串里拆出的候选规格（空格/顿号分隔），仅供回表核对
"""
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
ISSUE = "2021-06"

con = sqlite3.connect(DB)
con.execute("PRAGMA temp_store=MEMORY")
cur = con.cursor()
cols = [d[1] for d in cur.execute("PRAGMA table_info(info_price)")]
for c, t in (("spec_key", "TEXT"), ("struct_suspect", "INT"), ("spec_candidates", "TEXT")):
    if c not in cols:
        cur.execute("ALTER TABLE info_price ADD COLUMN %s %s" % (c, t))
        print("加列 %s" % c)
cur.execute("update info_price set struct_suspect=0, spec_key=NULL, spec_candidates=NULL where issue=?", (ISSUE,))

rows = cur.execute("""select id,name,ifnull(spec,''),ifnull(unit,''),city,price
                      from info_price where issue=? and price>0 and price_scope<>'非材料'""",
                   (ISSUE,)).fetchall()

# ① 合并规格串：空格/顿号分隔且 ≥2 段看起来像规格（含数字或 × * x）
grp = defaultdict(list)
for r in rows:
    grp[(r[1], r[2], r[3], r[4])].append(r)

merged = []          # (id, name, spec, parts)
dupe = []            # 同键多价
for (nm, sp, un, city), lst in grp.items():
    parts = [p for p in re.split(r"[\s、]+", sp.strip()) if p]
    DIM = re.compile(r"\d+\s*[*x×]\s*\d+")          # 尺寸形态：1000*420*150 / 600x600x30
    if len(parts) >= 2 and sum(1 for p in parts if DIM.search(p)) >= 2:
        merged.extend(lst)
        cur.execute("update info_price set struct_suspect=1, spec_candidates=? where id in (%s)"
                    % ",".join("?" * len(lst)), (" ".join(parts), *[x[0] for x in lst]))
    elif len(lst) > 1:
        prices = {x[5] for x in lst}
        if len(prices) > 1:
            dupe.extend(lst)
            cur.execute("update info_price set struct_suspect=1 where id in (%s)"
                        % ",".join("?" * len(lst)), [x[0] for x in lst])

# ② 空 spec 且同城多档（如水泥 397.5/447.5/510.0）
empty_multi = []
for (nm, sp, un, city), lst in grp.items():
    if not sp.strip() and len(lst) > 1 and len({x[5] for x in lst}) > 1:
        empty_multi.extend(lst)
        cur.execute("update info_price set struct_suspect=1 where id in (%s)"
                    % ",".join("?" * len(lst)), [x[0] for x in lst])

# ③ 可确定 spec_key 的：spec 单段且非空 → spec_key = 归一后的 spec
cur.execute("""update info_price set spec_key=lower(replace(replace(trim(spec),'*','x'),'×','x'))
               where issue=? and struct_suspect=0 and trim(ifnull(spec,''))<>''""", (ISSUE,))
con.commit()

tot = len(rows)
flag = cur.execute("select count(*) from info_price where issue=? and struct_suspect=1", (ISSUE,)).fetchone()[0]
nokey = cur.execute("select count(*) from info_price where issue=? and struct_suspect=1", (ISSUE,)).fetchone()[0]
print("\n2021-06 有价行 %d" % tot)
print("  合并规格串 : %4d 行（%d 组）" % (len(merged), len({(r[1], r[2]) for r in merged})))
print("  同键多价   : %4d 行（%d 组）" % (len(dupe), len({(r[1], r[2], r[4]) for r in dupe})))
print("  空spec多档 : %4d 行" % len(empty_multi))
print("  struct_suspect=1 合计 %d 行（spec_key=NULL，不参与横向离群判定）" % flag)

print("\n合并规格串样例：")
seen = set()
for r in merged:
    k = (r[1], r[2])
    if k in seen:
        continue
    seen.add(k)
    print("   %-16s spec=%r" % (r[1][:16], r[2][:60]))
    if len(seen) >= 6:
        break

print("\n空 spec 多档样例：")
seen = set()
for r in empty_multi:
    k = (r[1], r[4])
    if k in seen:
        continue
    seen.add(k)
    print("   %-12s %-6s 价=%s" % (r[1][:12], r[4], r[5]))
    if len(seen) >= 5:
        break

con.close()
