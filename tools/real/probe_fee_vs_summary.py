# -*- coding: utf-8 -*-
"""核 fee_result.total 与 project_summary 工程总造价的口径差（只读）。

问题（数据侧 2026-11-16 报）：合盛路 fee_result.total = 10,263,884.88（不带 0.945），
而 project_summary 工程总造价 = 9,699,371.21（= ×0.945）。两者内部各自自洽，跨表相减会得到第三个数。

本脚本回答三件事：
 ① 每一行 fee_result 的 regime / mode / total 各是多少，payload 里有没有下浮字段
 ② total 与 project_summary 总造价的关系（是否恰好等于 ×0.945）
 ③ 除合盛路外还有几个真实工程存在同样的差
"""
import glob
import json
import os
import sqlite3
import sys
from decimal import Decimal as D

WS = r"D:\dsh\计价软件"
REAL = os.path.join(WS, "out", "projects", "real")
K = D("0.945")


def _d(x):
    if x is None:
        return None
    s = str(x).strip().replace(",", "")
    return None if s in ("", "None", "null") else D(s)


def one(db):
    con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    tabs = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    if "fee_result" not in tabs or "project_summary" not in tabs:
        con.close()
        return None
    ps_total = None
    for r in con.execute("select label,amount from project_summary"):
        if "工程总造价" in str(r["label"] or ""):
            ps_total = _d(r["amount"])
    rows = []
    for r in con.execute("select id,regime,total,payload from fee_result order by id"):
        p = {}
        try:
            p = json.loads(r["payload"] or "{}")
        except Exception:
            pass
        keys = [k for k in p if ("下浮" in str(k) or "caliber" in str(k).lower()
                                 or "mode" in str(k).lower() or "下浮前" in str(k))]
        rows.append({"id": r["id"], "regime": r["regime"], "total": _d(r["total"]),
                     "mode": p.get("mode"), "fld": {k: p.get(k) for k in keys}})
    con.close()
    return {"db": os.path.relpath(db, WS), "ps_total": ps_total, "rows": rows}


print("=" * 100)
found = []
for db in sorted(glob.glob(os.path.join(REAL, "*", "project.db"))):
    r = one(db)
    if not r or not r["rows"]:
        continue
    name = os.path.basename(os.path.dirname(r["db"]))
    interesting = []
    for x in r["rows"]:
        t = x["total"]
        rel = ""
        if t is not None and r["ps_total"] is not None:
            if (t * K).quantize(D("0.01")) == r["ps_total"]:
                rel = "= 源表 ÷ 0.945（下浮前）"
            elif t == r["ps_total"]:
                rel = "= 源表（已下浮/一致）"
            else:
                rel = "≠源表（差 %s）" % (t - r["ps_total"])
        interesting.append((x, rel))
    if any("下浮前" in rel for _, rel in interesting):
        found.append((name, r["ps_total"], interesting))

for name, ps, items in found:
    print("库 %s ｜ project_summary 工程总造价 = %s" % (name, ps))
    for x, rel in items:
        print("   fee_result id=%-2s regime=%-6s mode=%-8s total=%-14s 下浮字段=%s ｜ %s"
              % (x["id"], x["regime"], x["mode"], x["total"], x["fld"], rel))
print("-" * 100)
print("存在「fee_result 为下浮前」的真实工程：%d 个 %s" % (len(found), [n for n, _, _ in found]))
print("=" * 100)
