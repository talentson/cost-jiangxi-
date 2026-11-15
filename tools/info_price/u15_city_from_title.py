# -*- coding: utf-8 -*-
"""按 2021-06 页标题回填归属（只认标题里明写市名的页）。

来源：out\\信息价\\ocr2021_blocks\\江西省材料价格参考信息2021年第6期.ocr.jsonl
      （4.8 MB / 46,703 条，mtime 11-11 12:41）—— 不是同目录那两个小件。
规则：页首出现「X市新增/补充部分地材」或「X市…汇总表」→ 该页行归属 X 市；
      标题只写「全省」「价格信息」等 → 不动，保持全省。
写入：city / price_scope / city_fix_note（只对 city='全省' 的行生效，可回滚）。
"""
import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
OCR = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl"
ISSUE = "2021-06"
CITY_RE = re.compile(r"(?:^|[年月])([\u4e00-\u9fa5]{2,3}市)(新增|补充|各（|各\()")
KNOWN_CITIES = ["南昌","景德镇","萍乡","九江","新余","鹰潭","赣州","吉安","宜春","抚州","上饶"]

bypage = defaultdict(list)
with open(OCR, encoding="utf-8") as f:
    for line in f:
        d = json.loads(line)
        bypage[str(d.get("page"))].append((float(d.get("y0") or 0), float(d.get("x0") or 0),
                                           d.get("text") or ""))

page_city = {}
for pg, blocks in bypage.items():
    top = [t for _, _, t in sorted(blocks)[:8]]
    for t in top:
        m = CITY_RE.search(t)
        if m and ("部分地材" in t or "汇总表" in t):
            c = m.group(1)
            c = next((k for k in KNOWN_CITIES if c.endswith(k) or c.startswith(k)), c)
            page_city[pg] = c
            break
print("可从标题判出市名的页：%d 页" % len(page_city))
for pg in ("110", "140", "88"):
    print("   p%-4s → %s" % (pg, page_city.get(pg, "（标题无市名，保持原样）")))

con = sqlite3.connect(DB)
con.execute("PRAGMA temp_store=MEMORY")
cur = con.cursor()
cols = [d[1] for d in cur.execute("PRAGMA table_info(info_price)")]
if "city_fix_note" not in cols:
    cur.execute("ALTER TABLE info_price ADD COLUMN city_fix_note TEXT")

cur.execute("""update info_price set city=substr(city,2)
               where issue=? and city like '月%'""", (ISSUE,))
print("已修正带『月』字城名 %d 行" % cur.rowcount)
changed = 0
detail = Counter()
for pg, city in page_city.items():
    rows = cur.execute("""select id, name, ifnull(city,''), ifnull(price_scope,'')
                          from info_price where issue=? and page=? and ifnull(city,'')='全省'""",
                       (ISSUE, pg)).fetchall()
    for rid, nm, _, sc in rows:
        cur.execute("""update info_price set city=?, price_scope=?, city_fix_note=?
                       where id=?""", (city, "CITY_市本级", "TITLE_p%s" % pg, rid))
        changed += 1
        detail[city] += 1
con.commit()
print("\n按页标题回填 city 的行数：%d" % changed)
for c, n in detail.most_common():
    print("   %-8s %d 行" % (c, n))

print("\n吸水砖相关四行回填后：")
for r in cur.execute("""select id, name, ifnull(spec,''), city, price, page, seq, ifnull(price_scope,'')
                        from info_price where issue=? and name like '%吸水砖%' order by id""", (ISSUE,)):
    print("   id=%s %-12s spec=%-12s city=%-6s 价=%-7s p%s/%s %s"
          % (r[0], r[1][:12], r[2][:12], r[3], r[4], r[5], r[6], r[7]))
con.close()
