# -*- coding: utf-8 -*-
"""两处修复（Chief 2026-11-13 派工 1、3）：
  ① 列错位：spec_key 落在单位词表里（m3/kg/t/m/m2/个/套/块…）→ 判解析错，
     置 struct_suspect=1、struct_reason='COLUMN_SHIFT'、spec_key=NULL；
  ② 顺序错：struct_suspect 原在归一之前算完，归一吸收后新成组的行没重算 →
     在归一后的 spec_key 上重算「同键多价」，补标。
"""
import re
import sqlite3
import sys
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
ISSUE = "2021-06"
UNIT_WORDS = {"m3", "m2", "kg", "t", "m", "km", "l", "ml", "个", "套", "块", "根", "台",
              "组", "副", "片", "张", "条", "支", "对", "座", "樘", "件", "工日", "元"}

con = sqlite3.connect(DB)
con.execute("PRAGMA temp_store=MEMORY")
cur = con.cursor()
cols = [d[1] for d in cur.execute("PRAGMA table_info(info_price)")]
if "struct_reason" not in cols:
    cur.execute("ALTER TABLE info_price ADD COLUMN struct_reason TEXT")
    print("加列 struct_reason")

# ── ① 列错位
bad = cur.execute("""select id, name, ifnull(spec,''), ifnull(spec_key,'')
                     from info_price where issue=? and lower(trim(ifnull(spec_key,''))) in (%s)"""
                  % ",".join("?" * len(UNIT_WORDS)),
                  (ISSUE, *sorted(UNIT_WORDS))).fetchall()
print("列错位（spec_key 是单位词）%d 行" % len(bad))
for r in bad[:8]:
    print("   id=%s %-16s spec=%r key=%r" % (r[0], r[1][:16], r[2][:20], r[3]))
cur.executemany("""update info_price set struct_suspect=1, struct_reason='COLUMN_SHIFT', spec_key=NULL
                   where id=?""", [(r[0],) for r in bad])

# ── ② 归一后重算同键多价
rows = cur.execute("""select id,name,ifnull(spec_key,''),ifnull(unit,''),city,price
                      from info_price where issue=? and price>0""", (ISSUE,)).fetchall()
grp = defaultdict(list)
for r in rows:
    grp[(r[1], r[2], r[3], r[4])].append(r)
newly = []
for k, lst in grp.items():
    if not k[1]:
        continue
    if len({x[5] for x in lst}) > 1:
        newly.extend(lst)
print("归一后同键多价：%d 行（其中此前未标=%d）"
      % (len(newly), len({x[0] for x in newly})))
cur.executemany("""update info_price set struct_suspect=1,
                          struct_reason=coalesce(nullif(struct_reason,''),'MULTI_PRICE_SAME_KEY')
                   where id=?""", [(x[0],) for x in newly])
con.commit()

stat = cur.execute("""select ifnull(struct_reason,'(无)'), count(*) from info_price
                      where issue=? and struct_suspect=1 group by 1 order by 2 desc""", (ISSUE,)).fetchall()
print("\nstruct_suspect=1 分类：")
for k, v in stat:
    print("   %-22s %d" % (k, v))
tot = cur.execute("select count(*) from info_price where issue=? and struct_suspect=1", (ISSUE,)).fetchone()[0]
print("合计 %d 行" % tot)

# 两个口径分开报（Chief/测试要求）
k0 = cur.execute("select count(*) from info_price where issue=? and price>0 and trim(ifnull(spec_key,''))=''", (ISSUE,)).fetchone()[0]
k0s0 = cur.execute("select count(*) from info_price where issue=? and price>0 and trim(ifnull(spec_key,''))='' and struct_suspect=0", (ISSUE,)).fetchone()[0]
print("\n口径分开：key 为空 %d 行（其中 struct_suspect=0 的 %d 行，属正常空规格）／待拆合计 %d 行"
      % (k0, k0s0, tot))
con.close()
