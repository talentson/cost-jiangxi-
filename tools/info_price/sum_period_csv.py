# -*- coding: utf-8 -*-
"""从 18 列 CSV 汇总六个互斥分项，核对与事实表 §2.2 的一致性。"""
import csv
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\out\信息价\_gate\逐期隔离与推断.csv"
rows = list(csv.DictReader(open(P, encoding="utf-8-sig")))
keys = ["hard_error_rows", "unit_missing_rows", "unit_wrong_rows",
        "seq_shift_rows", "city_unknown_rows", "no_reason_rows",
        "note_misread_rows", "inferred_unit_rows", "unusable"]
tot = {k: sum(int(r[k]) for r in rows) for k in keys}
print("期数", len(rows))
for k in keys:
    print(f"  {k:22} {tot[k]:>7}")
five = sum(tot[k] for k in ["hard_error_rows", "unit_missing_rows", "unit_wrong_rows",
                            "seq_shift_rows", "city_unknown_rows", "no_reason_rows"])
print("\n六项之和（应等于 unusable−note）:", five, "| unusable−note =", tot["unusable"] - tot["note_misread_rows"])
print("状态分布:", Counter(r["status"] for r in rows))
print("2021-06 行:", next(r for r in rows if r["period"] == "2021-06"))
