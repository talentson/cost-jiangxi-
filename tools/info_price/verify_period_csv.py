# -*- coding: utf-8 -*-
"""校验重出后的 CSV：列数、行数、恒等式、5 期增量、以及「两列可省」的证据。"""
import csv, sys
sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\out\信息价\_gate\逐期隔离与推断.csv"
rows = list(csv.DictReader(open(P, encoding="utf-8-sig")))
print("列数", len(rows[0]), "｜行数", len(rows))
print("列名：", list(rows[0].keys()))
tot_u = sum(int(r["unusable"]) for r in rows)
tot_rows = sum(int(r["rows"]) for r in rows)
e8 = sum(int(r["hard_error_rows"]) + int(r["unit_missing_rows"]) + int(r["unit_wrong_rows"]) +
         int(r["seq_shift_rows"]) + int(r["city_unknown_rows"]) + int(r["no_reason_rows"]) +
         int(r["price_parse_err_rows"]) + int(r["source_print_err_rows"]) for r in rows)
note = sum(int(r["note_misread_rows"]) for r in rows)
print("sum(unusable)=%d  sum(rows)=%d  八项=%d  注记=%d  5+1=%d/%d"
      % (tot_u, tot_rows, e8, note,
         sum(int(r["price_parse_err_rows"]) for r in rows),
         sum(int(r["source_print_err_rows"]) for r in rows)))
bad = [r["period"] for r in rows
       if int(r["hard_error_rows"]) + int(r["unit_missing_rows"]) + int(r["unit_wrong_rows"]) +
          int(r["seq_shift_rows"]) + int(r["city_unknown_rows"]) + int(r["no_reason_rows"]) +
          int(r["price_parse_err_rows"]) + int(r["source_print_err_rows"]) != int(r["unusable"])]
print("逐期恒等式不通过：", bad or "无")

print("\n== 两列是否可省（若要压回 18 列）==")
same = [r["period"] for r in rows if r["hard_pct"] != r["hard_pct_ex_note"]]
print("  hard_pct != hard_pct_ex_note 的期：", same or "无（53 期全同值）")
pool_ok = all(abs(float(r["pool_pct"]) - round(int(r["pool_unusable"]) / int(r["pool_rows"]) * 100, 3)) < 1e-9
              for r in rows if r["pool_rows"])
print("  pool_pct 是否等于 pool_unusable/pool_rows：", "是（可算）" if pool_ok else "否")

print("\n== 5 期增量（对照落库前 10,903 口径）==")
for p in ("2021-08", "2021-09", "2021-10", "2024-03", "2024-04"):
    r = [x for x in rows if x["period"] == p][0]
    print("  %s unusable=%s  pp=%s sp=%s" % (p, r["unusable"], r["price_parse_err_rows"], r["source_print_err_rows"]))
