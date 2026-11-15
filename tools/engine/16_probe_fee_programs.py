# -*- coding: utf-8 -*-
"""打印 Glodon 取费程序里几个关键程序的完整行，用于对 02 规格校正。"""
import csv
import io
import pathlib
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(r"D:\dsh\计价软件")
rows = list(csv.DictReader(open(BASE / "out" / "取费程序_江西2017.csv", encoding="utf-8-sig")))

want = [
    "定额计价工料法__费用文件__一般计税__建筑__建筑工程.ZYFY",
    "清单计价__费用文件__一般计税__建筑__建筑工程.ZYFY",
    "清单计价__费用文件__一般计税__多专业汇总.FY",
    "清单计价__单价构成__增值税__一般计税__估价项目.DJ",
    "定额计价工料法__单价构成__一般计税__安装工程.DJ",
    "清单计价__单价构成__增值税(简易计税)__简易计税__估价项目.DJ",
]
by = {}
for r in rows:
    by.setdefault(r["__file"], []).append(r)
for w in want:
    if w not in by:
        print("!! 未找到", w)
        continue
    print("\n" + "=" * 100)
    print("PROGRAM:", w, "rows", len(by[w]))
    for r in by[w]:
        print("  %-5s %-26s ratio=%-7s base=%-46s remark=%s" % (
            r["CostCode"], r["Description"], r["CostRatio"], r["BaseAmount"][:46],
            r["BaseAmountRemark"][:60]))
print("\n=== 字段取值样例 ===")
print(rows[0].keys())
