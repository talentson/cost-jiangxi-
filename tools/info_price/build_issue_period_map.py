# -*- coding: utf-8 -*-
"""生成 issue → period(YYYY-NN) 映射表，供引擎直接加载，避免各自解析写法。

规则：
  1) 纯 'YYYY-MM' → period 直接用
  2) 长串（目录名）→ 解析「第N期」取 N（期号月，不是目录日期里的发布月）
  3) 都解析不出 → UNKNOWN（不猜）
输出：out/信息价/_gate/issue_period_map.csv（issue,period,rows,publish_date_guess,src_rule）
"""
import csv
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\issue_period_map.csv"

issues = []
con = sqlite3.connect(DB)
cur = con.cursor()
for issue, rows in cur.execute("select issue, count(*) from info_price group by issue order by issue"):
    issues.append((issue, rows))
con.close()

RE_MM = re.compile(r"^(\d{4})-(\d{2})$")
RE_NO = re.compile(r"(\d{4})\s*年\s*第\s*(\d{1,2})\s*期")
RE_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")


def to_period(issue):
    m = RE_MM.match(issue)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}", "YYYY-MM直取"
    m = RE_NO.search(issue)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}", "第N期"
    return "UNKNOWN", "无法解析"


def pub_date(issue):
    m = RE_DATE.match(issue)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""


rows_out = []
seen = {}
for issue, n in issues:
    period, rule = to_period(issue)
    seen.setdefault(period, []).append(issue)
    rows_out.append({"issue": issue, "period": period, "rows": n,
                     "publish_date_guess": pub_date(issue), "src_rule": rule})

conflict = {p: v for p, v in seen.items() if len(v) > 1}
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["issue", "period", "rows", "publish_date_guess", "src_rule"])
    w.writeheader()
    w.writerows(rows_out)

print("issues", len(rows_out), "-> ", OUT)
print("UNKNOWN:", [r["issue"] for r in rows_out if r["period"] == "UNKNOWN"])
print("CONFLICT:", conflict)
from collections import Counter
c = Counter(r["src_rule"] for r in rows_out)
print("规则分布", dict(c))
print("period 首尾", sorted(seen)[:3], sorted(seen)[-3:])
