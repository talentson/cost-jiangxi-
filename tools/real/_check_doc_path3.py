# -*- coding: utf-8 -*-
"""核验「一页纸缺陷说明」第三条复现路径：13 本 project.db 的 fee_result（直价重算）。"""
import glob
import os
import sqlite3
from decimal import Decimal

WS = r"D:\dsh\计价软件"
EXPECT = {          # 初稿「二、逐本金额」的「按表内 9% 税率重算」列
    "滨江西路": "15012655.04", "创元路": "2317768.05", "瓷苑路": "5983107.89",
    "丰源路": "5992251.43", "合盛路": "10263884.88", "龙井路": "4796768.53",
    "长城创域路": "14566566.27", "长虹路": "5268875.57", "正佳路": "10096629.94",
    "直航路": "2306129.60", "致远路": "5324218.22", "兴园路": "26911142.70",
    "梧桐大道附属": "11301883.47",
}
TOTAL = Decimal("120141881.59")

rows, total, skipped = [], Decimal(0), []
for p in sorted(glob.glob(os.path.join(WS, "out", "projects", "real", "白改黑-*"))):
    name = os.path.basename(p).replace("白改黑-", "")
    if name not in EXPECT:          # 项目级=项目汇总工程，无清单，无直价 fee_result（不参与逐本核算）
        skipped.append(name)
        continue
    db = os.path.join(p, "project.db")
    if not os.path.exists(db):
        rows.append((name, "缺 project.db", "", ""))
        continue
    con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    n = con.execute("select count(*) from fee_result").fetchone()[0]
    last = con.execute("select regime,total,created_at from fee_result"
                       " order by id desc limit 1").fetchone()
    con.close()
    if last is None:
        rows.append((name, "无 fee_result", "0", ""))
        continue
    t = Decimal(str(last["total"]))
    total += t
    ok = str(t.quantize(Decimal("0.01"))) == EXPECT.get(name)
    rows.append((name, str(t.quantize(Decimal("0.01"))),
                 "%s@%s" % (n, last["regime"]), "OK" if ok else
                 "≠初稿 %s" % EXPECT.get(name, "（初稿无此行）")))

print("%-14s %-14s %-12s %s" % ("单位工程", "fee_result 总造价", "行数@口径", "核对"))
for r in rows:
    print("%-14s %-14s %-12s %s" % r)
print()
print("13 本合计 = %s（初稿 %s，差 %s）" % (
    total.quantize(Decimal("0.01")), TOTAL, (total - TOTAL).quantize(Decimal("0.01"))))
bad = [r[0] for r in rows if r[3] not in ("OK",)]
print("不参与核算：%s（项目汇总工程，无清单/fee_result）" % "、".join(skipped))
print("RESULT=%s" % ("PASS" if len(rows) == 13 and not bad and total == TOTAL else
                    "FAIL:" + ",".join(bad)))
