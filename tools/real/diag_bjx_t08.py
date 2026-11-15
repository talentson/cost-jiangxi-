# -*- coding: utf-8 -*-
"""看滨江西路 表-08 的分部标题与末尾项（39,298.02 大型机械进出场挂在哪）。"""
import sys
sys.path.insert(0, r"D:\dsh\计价软件\tools\real")
from openpyxl import load_workbook
import build_real_dataset as B

P = (r"D:\dsh\计价软件\samples\白改黑\高新区航空小镇基础设施一期工程（结算审核）"
     r"\白改黑道路及梧桐大道附属\滨江西路\滨江西路.xlsx")
wb = load_workbook(P, data_only=True)
ws = B.sheet(wb, "表-08")
rows = []
for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
    c = B.cs(row)
    if not any(c):
        continue
    name = c[2] if len(c) > 2 else ""
    code = c[1] if len(c) > 1 else ""
    amt = B.num(c[8]) if len(c) > 8 else None
    if "项目编码" in " ".join(c[:4]):
        print("HEADER r", ri)
        continue
    if ri < 3:
        continue
    if not code and name:
        print("SECTION r%-4d %s   额=%s" % (ri, name[:40], amt))
    elif code:
        rows.append((ri, c[0], code, name[:20], c[4] if len(c) > 4 else "", amt))
print("")
print("末 8 项:")
for r in rows[-8:]:
    print("   ", r)
items = B.parse_t08(ws)
print("")
print("kind=单价措施 的项:", [(x["code"], x["name"][:16], x["amount"]) for x in items if x["kind"] == "单价措施"])
