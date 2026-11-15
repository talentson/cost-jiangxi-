# -*- coding: utf-8 -*-
"""为 2021-06 景德镇市本级 13 行 usable=0 生成处置建议表（供数据侧一次应用）。

判据（按今天的口径）：
  - 水/电：族分组错导致误判离群 → 恢复 usable=1，原因码改 FAMILY_MISGROUP
  - 单位空：UNIT_MISSING → 走单位回填（回填成功后 VERIFIED_BACKFILL，回填前保持 0）
  - 单位错写（n²→m²、m²→m³）：UNIT_WRONG → 回填后恢复
  - 超 MAD 且单位也可疑：先改单位再重判
输出：out/信息价/_gate/2021-06_13行处置建议.csv
"""
import csv
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\2021-06_13行处置建议.csv"

FIX = {
    ("水", ""): ("RECOVER", "FAMILY_MISGROUP", "水族混入防水卷材致中位抬高，3.12 元/m3 正常"),
    ("电", ""): ("RECOVER", "FAMILY_MISGROUP", "电族混入静电喷涂铝型材致中位抬高，0.65 元/kwh 正常"),
    ("内墙铝塑板", "3mm"): ("BACKFILL_UNIT", "UNIT_WRONG", "n² 应为 m²（OCR 字形错）"),
    ("内墙铝塑板", "4mm"): ("BACKFILL_UNIT", "UNIT_WRONG", "n² 应为 m²（OCR 字形错）"),
    ("杉木板、枋料", "综合"): ("RECHECK_AFTER_UNIT", "UNIT_WRONG", "m² 疑为 m³（2200 元/m² 异常）"),
}

con = sqlite3.connect(DB, uri=True)
cur = con.cursor()
rows = list(cur.execute("""select page,seq,name,spec,unit,price,usable,suspect_reason,suspect_flag
   from info_price where issue='2021-06' and city='景德镇' and price_scope like 'CITY%' and usable=0
   order by page, name"""))
con.close()

out = []
for page, seq, name, spec, unit, price, usable, reason, flag in rows:
    key = (name, spec or "")
    action, code, note = FIX.get(key, (None, None, None))
    if action is None:
        if not (unit or "").strip():
            action, code, note = ("BACKFILL_UNIT", "UNIT_MISSING", "单位列为空，需同页同格 400dpi 回填")
        else:
            action, code, note = ("MANUAL", "PRICE_OUTLIER", "需人工回原图确认")
    out.append({"页": page, "序号": seq, "名称": name, "规格": spec, "单位": unit,
                "价格": price, "现usable": usable, "现原因": reason or flag or "",
                "处置": action, "建议原因码": code, "说明": note})

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
    w.writeheader()
    w.writerows(out)

from collections import Counter
print("行数", len(out), "→", OUT)
for k, v in Counter(r["处置"] for r in out).items():
    print(f"  {k}: {v}")
for r in out:
    print(f"  p{r['页']:<3} {r['名称'][:16]:<18} {r['单位'] or '(空)':<5} {r['价格']:<10} → {r['处置']:<20} {r['建议原因码']}")
