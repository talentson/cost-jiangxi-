# -*- coding: utf-8 -*-
"""核 fee_result 每一代：id、是否带『下浮』键、total 与 project_summary 的关系。只读。"""
import json
import sqlite3
from decimal import Decimal
from pathlib import Path

WS = Path(r"D:\dsh\计价软件")
DB = WS / "out" / "projects" / "real" / "白改黑-合盛路" / "project.db"

con = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
sm = dict(con.execute("select label, amount from project_summary"))
tot_sm = Decimal(str(sm["工程总造价"]))
print("project_summary 工程总造价 = %s" % tot_sm)
print()
print("%-3s %-20s %-10s %14s  %-8s %s" % ("id", "created_at", "total", "total/0.945", "下浮键", "payload 里的下浮取值"))
print("-" * 110)
for rid, payload, total, created in con.execute(
        "select id, payload, total, created_at from fee_result order by id"):
    p = json.loads(payload) if payload else {}
    has = "下浮" in p
    val = p.get("下浮") if has else None
    t = Decimal(str(total))
    raw = (t / Decimal("0.945")).quantize(Decimal("0.01"))
    print("%-3s %-20s %14s  %14s  %-8s %s" % (rid, created, t, raw, "有" if has else "无", val))
    if abs(t - tot_sm) < Decimal("0.005"):
        print("      → total == project_summary（新代/已下浮）")
    elif abs(raw - tot_sm) < Decimal("0.005"):
        print("      → total×0.945 == project_summary（旧代/未下浮）")
    else:
        print("      → 两者都不是")
con.close()
