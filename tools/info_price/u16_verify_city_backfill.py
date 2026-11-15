# -*- coding: utf-8 -*-
"""回填抽验：city 取值分布 + 与 OCR 页首逐页对照命中率。

做法：从正式 OCR 件取每页页首标题 → 解析市名 → 与库内该页所有行的 city 对照，
逐页给出「标题市名 / 库内 city 取值 / 是否一致 / 行数」，再给总体一致率。
不一致的页全部列出，不抽样。
"""
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
OCR = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl"
ISSUE = "2021-06"
CITIES = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]
CITY_RE = re.compile(r"([\u4e00-\u9fa5]{2}市)(新增|补充|各（|各\()")

bypage = defaultdict(list)
with open(OCR, encoding="utf-8") as f:
    for line in f:
        d = json.loads(line)
        bypage[str(d.get("page"))].append((float(d.get("y0") or 0), float(d.get("x0") or 0),
                                           d.get("text") or ""))
title_city = {}
for pg, blocks in bypage.items():
    for _, _, t in sorted(blocks)[:8]:
        m = CITY_RE.search(t)
        if m and ("部分地材" in t or "汇总表" in t):
            c = next((k for k in CITIES if m.group(1).startswith(k)), None)
            if c:
                title_city[pg] = (c, t.strip())
            break

print("OCR 里有市名的页：%d 页" % len(title_city))

con = sqlite3.connect(DB)
con.execute("PRAGMA temp_store=MEMORY")
cur = con.cursor()

ok_pages = bad_pages = 0
rows_ok = rows_bad = 0
print("\n页  标题市名  库内 city 分布                    行数  一致")
for pg in sorted(title_city, key=lambda x: int(x)):
    c, title = title_city[pg]
    dist = cur.execute("""select ifnull(city,''), count(*) from info_price
                          where issue=? and page=? group by 1 order by 2 desc""",
                       (ISSUE, pg)).fetchall()
    n = sum(x[1] for x in dist)
    cities = {x[0] for x in dist}
    same = cities == {c}
    ok_pages += 1 if same else 0
    bad_pages += 0 if same else 1
    rows_ok += n if same else 0
    rows_bad += 0 if same else n
    print("p%-4s %-6s %-34s %4d  %s" % (pg, c, "/".join("%s:%d" % (k or "(空)", v) for k, v in dist),
                                        n, "✔" if same else "✘"))

print("\n逐页一致：%d / %d 页（%.1f%%）；行级一致 %d / %d（%.1f%%）"
      % (ok_pages, ok_pages + bad_pages, 100.0 * ok_pages / (ok_pages + bad_pages),
         rows_ok, rows_ok + rows_bad, 100.0 * rows_ok / (rows_ok + rows_bad) if rows_ok + rows_bad else 0))

print("\n回填后全期 city 取值分布：")
for c, n in cur.execute("""select ifnull(city,'(空)'), count(*) from info_price
                            where issue=? group by 1 order by 2 desc""", (ISSUE,)):
    print("   %-10s %5d" % (c, n))

bad = cur.execute("select count(*) from info_price where issue=? and city like '月%'", (ISSUE,)).fetchone()[0]
print("\n残留带『月』城名：%d 行" % bad)
fx = cur.execute("""select count(*), count(distinct city) from info_price
                    where issue=? and city_fix_note is not null""", (ISSUE,)).fetchone()
print("有 city_fix_note 的行：%d 行 / %d 个市" % fx)
con.close()
