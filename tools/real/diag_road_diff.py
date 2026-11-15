# -*- coding: utf-8 -*-
"""诊断：滨江西路差 39298.02 的来源；合盛路多出的 1 条是什么。"""
import os
from decimal import Decimal
from openpyxl import load_workbook

ROOT = r"D:\dsh\计价软件"
SRC = os.path.join(ROOT, "samples", "白改黑",
                   "1、高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核书）",
                   "高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程")
import sys
sys.path.insert(0, os.path.join(ROOT, "tools", "real"))
from parse_audit_books import parse_fenbu, num, find_sheet, cells  # noqa

for road in ("滨江西路", "合盛路"):
    p = os.path.join(SRC, road, road + ".xlsx")
    wb = load_workbook(p, data_only=True)
    sn = find_sheet(wb, "分部")
    ws = wb[sn]
    items, subtot, pend = parse_fenbu(ws)
    print("=" * 90)
    print("##", road, "items=", len(items), "subtot=", len(subtot))
    # 找没有编码但有金额的行（被跳过的）
    header_seen = False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        c = cells(ws, row)
        if "项目编码" in " ".join(c[:4]):
            header_seen = True
            continue
        if not header_seen or not any(c):
            continue
        a, b, name = c[0], c[1], c[2]
        amt = num(c[11])
        if b.strip() or amt is None:
            continue
        if name.startswith("编制人") or "工程名称" in a:
            continue
        print("   无编码行 r%-4d A=%-4s C=%-22s 审定额=%s 送审额=%s"
              % (ri, a, name[:22], amt, num(c[7])))
    print("   分部小计:", [(s["section"], s["amount_audit"]) for s in subtot])
    print("   末 5 条:", [(x["code"], x["name"][:14], x["amount_audit"]) for x in items[-5:]])
