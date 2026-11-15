# -*- coding: utf-8 -*-
"""按 hard_pct_ex_note（不含注记误取）逐期判准入：>0.5% 的期次列出来。"""
import csv
import sys

sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\out\信息价\_gate\逐期隔离与推断.csv"
rows = list(csv.DictReader(open(P, encoding="utf-8-sig")))
fail = [r for r in rows if float(r["hard_pct_ex_note"]) > 0.5]
ok = [r for r in rows if float(r["hard_pct_ex_note"]) <= 0.5]
print(f"总期数 {len(rows)}｜<=0.5% {len(ok)}｜>0.5% {len(fail)}")
print("\n超过 0.5% 的期次（hard_pct_ex_note）：")
for r in sorted(fail, key=lambda x: -float(x["hard_pct_ex_note"])):
    print(f"   {r['period']}  rows={r['rows']:>6}  hard={r['hard_error_rows']:>4}  "
          f"ex_note={r['hard_pct_ex_note']:>5}%  note={r['note_misread_rows']:>4}  状态={r['status']}")
print("\n<=0.5% 的期次里 2023–26 部分：")
for r in ok:
    if r["period"] >= "2023":
        print(f"   {r['period']}  ex_note={r['hard_pct_ex_note']}%  状态={r['status']}")
