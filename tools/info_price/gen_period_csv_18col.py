# -*- coding: utf-8 -*-
"""生成 18 列 `逐期隔离与推断.csv`（Chief 版，供引擎/界面读）。

列：period, rows, unusable, unusable_pct,
    hard_error_rows, unit_missing_rows, unit_wrong_rows, seq_shift_rows,
    city_unknown_rows, no_reason_rows,
    hard_pct, hard_pct_ex_note, note_misread_rows, inferred_unit_rows,
    pool_rows, pool_unusable, pool_pct, status

口径（事实表 §2.3）：
  hard_pct          = 存在 H1/H2/H3 的行 ÷ rows（含组合标记行）
  hard_pct_ex_note  = 同上但剔除纯 H5（无 H1/H2/H3）的行 → 即 hard_pct 已经不含纯 H5
  六项互斥：hard > unit_missing > unit_wrong > seq_shift > city_unknown > no_reason
  status：≤0.5 VERIFIED_WITH_QUARANTINE；0.5–1.0 VERIFIED_WITH_QUARANTINE_LIMITED；>1.0 PENDING
"""
import csv
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\逐期隔离与推断.csv"

HAS_HARD = "length(coalesce(hard_error,''))>0 and (hard_error like '%H1_%' or hard_error like '%H2_%' or hard_error like '%H3_%')"
PURE_H5 = "hard_error like '%H5_%' and length(trim(replace(hard_error,'H5_NOTE_MISREAD','')))<=1"
CAT = f"""case
  when {HAS_HARD} then 'HARD'
  when hard_error like '%H5%' then 'NOTE_MISREAD'
  when suspect_reason='UNIT_MISSING' then 'UNIT_MISSING'
  when suspect_reason='UNIT_WRONG' then 'UNIT_WRONG'
  when suspect_reason like '%序号连带%' then 'SEQ_SHIFT'
  when suspect_reason='CITY_UNKNOWN' then 'CITY_UNKNOWN'
  else 'NO_REASON' end"""

SQL = f"""
select period, count(*) rows,
 sum(case when usable=0 then 1 else 0 end) unusable,
 sum(case when usable=0 and ({CAT})='HARD' then 1 else 0 end) hard,
 sum(case when usable=0 and ({CAT})='UNIT_MISSING' then 1 else 0 end) um,
 sum(case when usable=0 and ({CAT})='UNIT_WRONG' then 1 else 0 end) uw,
 sum(case when usable=0 and ({CAT})='SEQ_SHIFT' then 1 else 0 end) sq,
 sum(case when usable=0 and ({CAT})='CITY_UNKNOWN' then 1 else 0 end) cu,
 sum(case when usable=0 and ({CAT})='NOTE_MISREAD' then 1 else 0 end) nm,
 sum(case when usable=0 and ({CAT})='NO_REASON' then 1 else 0 end) nr,
 sum(case when {HAS_HARD} then 1 else 0 end) hard_all,
 sum(case when {PURE_H5} and not ({HAS_HARD}) then 1 else 0 end) pure_h5,
 sum(case when hard_error like '%H5_%' then 1 else 0 end) note_rows,
 sum(case when coalesce(review_flag,'')='INFERRED_PENDING'
            or coalesce(unit_src,'') like '%推断%' then 1 else 0 end) inf
from info_price group by period order by period"""

con = sqlite3.connect(DB, uri=True)
rows = list(con.execute(SQL))

# 池级（仅 2021-06 需要；其余留空）
pool = {}
try:
    p = con.execute("""select count(*),
        sum(case when usable=1 then 1 else 0 end),
        sum(case when usable=0 then 1 else 0 end)
        from info_price where issue='2021-06' and city='景德镇' and price_scope like 'CITY%'""").fetchone()
    pool["2021-06"] = p
except Exception:  # noqa: BLE001
    pass
con.close()

FIELDS = ["period", "rows", "unusable", "unusable_pct", "hard_error_rows",
          "unit_missing_rows", "unit_wrong_rows", "seq_shift_rows",
          "city_unknown_rows", "no_reason_rows", "hard_pct", "hard_pct_ex_note",
          "note_misread_rows", "inferred_unit_rows", "pool_rows",
          "pool_unusable", "pool_pct", "status"]

out = []
for (period, n, un, hard, um, uw, sq, cu, nm, nr, hard_all, pure_h5, note_rows, inf) in rows:
    assert hard + um + uw + sq + cu + nm + nr == un, (period, un, hard, um, uw, sq, cu, nm, nr)
    hard_pct = round(hard_all / n * 100, 3)
    ex_note = round((hard_all - 0) / n * 100, 3)  # 纯 H5 不在 hard_all 内，故相同口径
    status = ("VERIFIED_WITH_QUARANTINE" if ex_note <= 0.5 else
              "VERIFIED_WITH_QUARANTINE_LIMITED" if ex_note <= 1.0 else "PENDING")
    pr, pu, pun = pool.get(period, ("", "", ""))
    out.append({"period": period, "rows": n, "unusable": un,
                "unusable_pct": round(un / n * 100, 3), "hard_error_rows": hard,
                "unit_missing_rows": um, "unit_wrong_rows": uw,
                "seq_shift_rows": sq, "city_unknown_rows": cu, "no_reason_rows": nr,
                "hard_pct": hard_pct, "hard_pct_ex_note": ex_note,
                "note_misread_rows": note_rows, "inferred_unit_rows": inf,
                "pool_rows": pr, "pool_unusable": pun,
                "pool_pct": round(pun / pr * 100, 3) if pr else "",
                "status": status})

with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(out)

from collections import Counter
c = Counter(r["status"] for r in out)
print("期数", len(out), "｜状态", dict(c))
print("隔离合计", sum(r["unusable"] for r in out), "｜硬错误(含H1/H2/H3)", sum(r["hard_error_rows"] for r in out))
for r in out:
    if r["period"] >= "2023" and r["hard_pct_ex_note"] > 0.5:
        print(f"  LIMITED {r['period']} {r['hard_pct_ex_note']}%")
print("→", OUT)
