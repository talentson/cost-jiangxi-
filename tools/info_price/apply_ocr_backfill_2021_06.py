# -*- coding: utf-8 -*-
"""把 OCR 修复结果回填进 info_price（2021-06）。

规则：
  1. 只处理 `_gate\ocr2021_06_repair.csv` 里 price_changed='Y' 的行；
  2. 用 (page, seq, name, spec) 在库内唯一命中才更新，命中 0 或多于 1 行 → 跳过并记录；
  3. 新价格必须是纯数字且 >0；单位保持原样（本次只修价格）；
  4. 更新字段：price、price_src='OCR_REPAIR'、hard_error 清除 H1/H2（保留 H3*）、usable=1（若单位合格）；
  5. 输出 `_gate\ocr2021_06_backfill_记录.csv`；执行前备份库文件。
"""
import csv
import os
import shutil
import sqlite3
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
REPAIR = r"D:\dsh\计价软件\out\信息价\_gate\ocr2021_06_repair.csv"
LOG = r"D:\dsh\计价软件\out\信息价\_gate\ocr2021_06_backfill_记录.csv"

VALID_UNITS = {"m", "m2", "m3", "kg", "t", "个", "只", "套", "台", "块", "张", "根", "副",
               "组", "樘", "扇", "千块", "m²", "m³", "kwh", "kw/h", "月", "株", "丛", "袋",
               "桶", "卷", "件", "片", "座", "处", "对", "双", "延米", "km", "千米", "吨", "米"}

rows = [r for r in csv.DictReader(open(REPAIR, encoding="utf-8-sig"))
        if r["price_changed"] == "Y" and r["new_price"].strip()]
print("候选行(price_changed=Y)", len(rows))

bak = DB + f".bak_ocrfix_{time.strftime('%Y%m%d_%H%M%S')}"
shutil.copy2(DB, bak)
print("备份", bak)

con = sqlite3.connect(DB)
cur = con.cursor()
applied, skipped = [], []
for r in rows:
    page, seq, name, spec = r["page"], r["seq"], r["name"], r["spec"]
    np_ = r["new_price"].strip()
    try:
        v = float(np_)
    except ValueError:
        skipped.append((page, seq, name, "新价非数字", np_))
        continue
    if v <= 0:
        skipped.append((page, seq, name, "新价非正", np_))
        continue
    q = """select id, price, unit, hard_error, usable from info_price
           where issue='2021-06' and page=? and seq=? and name=? and spec=?"""
    hits = list(cur.execute(q, (int(page), seq, name, spec)))
    if len(hits) != 1:
        skipped.append((page, seq, name, f"库内命中 {len(hits)} 行", np_))
        continue
    rid, old_price, unit, herr, usable = hits[0]
    # 清 H1/H2，保留 H3*
    parts = [p for p in (herr or "").split(",") if p and not (p.startswith("H1_") or p.startswith("H2_"))]
    new_herr = ",".join(parts)
    unit_ok = (unit or "").strip() in VALID_UNITS
    new_usable = 1 if unit_ok and not new_herr else 0
    cur.execute("""update info_price set price=?, price_src='OCR_REPAIR', hard_error=?, usable=?
                   where id=?""", (v, new_herr or None, new_usable, rid))
    applied.append((rid, page, seq, name, old_price, v, unit, new_herm if False else new_herr, new_usable))

con.commit()

with open(LOG, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["id", "page", "seq", "name", "old_price", "new_price", "unit", "hard_error_after", "usable_after"])
    for a in applied:
        w.writerow(a)
    for s in skipped:
        w.writerow(["", s[0], s[1], s[2], "", s[3], "", "", "SKIPPED: " + s[3]])

print(f"已回填 {len(applied)} 行｜跳过 {len(skipped)} 行 → {LOG}")
con.close()
