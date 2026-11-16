# -*- coding: utf-8 -*-
"""把 NAS 金样本里「库外定额编号」尝试对齐到 2004 库编号，并输出对齐表。

规则（保守，按置信度排序，命中即停）：
  1) 原编号直接存在 → 不动
  2) 编号无字母前缀（如 1-134）→ 按清单章补前缀（0101→A1）得 A1-134
  3) 编号是 A9-999 但库中只有 9-999 → 去前缀再试
  4) 仍无 → 记为 UNMAPPED，不猜
输出：out/nas_quota_code_map.csv（原编号, 映射编号, 规则, 来源清单数）
"""
from __future__ import annotations

import csv
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
OUT = os.path.join(WS, "out", "nas_quota_code_map.csv")

CHAPTER_BY_BB = {
    "01": "A1", "02": "A2", "03": "A3", "04": "A4", "05": "A5",
    "06": "A6", "07": "A7", "08": "A8", "09": "A9", "10": "A10",
}

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
in_db = {r[0] for r in con.execute("SELECT DISTINCT 编号 FROM quota")}
rows = con.execute("SELECT 清单编码, 定额编号 FROM bill_quota_map_nas").fetchall()

by_no: dict[str, set[str]] = {}
for bill, no in rows:
    by_no.setdefault(str(no), set()).add(str(bill))

NUM = re.compile(r"^([A-Z]{0,2})(\d{1,2})-(\d{1,3})$")


def chapter_of(bill: str) -> str | None:
    d = "".join(ch for ch in bill if ch.isdigit())
    if bill.upper().startswith(("AB", "AA")):
        return "A10"
    if len(d) >= 4 and d.startswith("01"):
        return CHAPTER_BY_BB.get(d[2:4])
    return None


out_rows = []
stats = {"in_db": 0, "补前缀": 0, "去前缀": 0, "UNMAPPED": 0}
for no, bills in sorted(by_no.items()):
    if no in in_db:
        out_rows.append((no, no, "原编号", len(bills)))
        stats["in_db"] += 1
        continue
    m = NUM.match(no.strip().upper())
    mapped = None
    rule = "UNMAPPED"
    if m and not m.group(1):
        for bill in bills:
            ch = chapter_of(bill)
            if not ch:
                continue
            cand = f"{ch}-{m.group(3)}"
            if cand in in_db:
                mapped, rule = cand, "补前缀"
                break
    if not mapped and m and m.group(1):
        cand = f"{m.group(2)}-{m.group(3)}"
        if cand in in_db:
            mapped, rule = cand, "去前缀"
    if mapped:
        stats[rule] += 1
        out_rows.append((no, mapped, rule, len(bills)))
    else:
        stats["UNMAPPED"] += 1
        out_rows.append((no, "", "UNMAPPED", len(bills)))

with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["原编号", "映射编号", "规则", "来源清单数"])
    w.writerows(out_rows)
print("编号种类:", len(by_no), stats, "->", OUT)
