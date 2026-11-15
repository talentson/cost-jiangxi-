# -*- coding: utf-8 -*-
"""合盛路：我的解析结果 vs Chief 的 58 行 CSV 逐码对比。"""
import os, csv
from decimal import Decimal
from openpyxl import load_workbook
import sys
sys.path.insert(0, r"D:\dsh\计价软件\tools\real")
from parse_audit_books import parse_fenbu, find_sheet

ROOT = r"D:\dsh\计价软件"
SRC = (r"D:\dsh\计价软件\samples\白改黑\1、高新区航空小镇基础设施一期工程设计采购施工总承包工程"
       r"（白改黑道路及梧桐大道附属）工程（审核书）\高新区航空小镇基础设施一期工程设计采购施工总承包工程"
       r"（白改黑道路及梧桐大道附属）工程\合盛路\合盛路.xlsx")
wb = load_workbook(SRC, data_only=True)
items, subtot, pend = parse_fenbu(wb[find_sheet(wb, "分部")])
mine = {}
for it in items:
    mine.setdefault(it["code"], []).append(it)

chief = list(csv.DictReader(open(r"D:\dsh\计价软件\out\real\合盛路_清单明细.csv", encoding="utf-8-sig")))
print("我的条数:", len(items), " Chief 条数:", len(chief))
cc = {}
for r in chief:
    cc.setdefault(r["项目编码"], []).append(r)
print("")
print("多出的码:", [ (k, len(v), [x["name"] for x in v]) for k, v in mine.items() if k not in cc ])
print("缺的码  :", [k for k in cc if k not in mine])
multi = [(k, len(v)) for k, v in mine.items() if len(v) > 1]
print("同码多行:", multi)
for k, n in multi:
    for it in mine[k]:
        print("   ", k, it["name"][:20], it["amount_audit"], "r", it["page"])
