# -*- coding: utf-8 -*-
"""探针：合盛路审核书工作簿的 sheet 结构 + 解析器识别结果 + 措施/规费/税金表可用字段。"""
import importlib.util
import os

import openpyxl

WS = r"D:\dsh\计价软件"
X = os.path.join(WS, "samples", "白改黑",
                 "高新区航空小镇基础设施一期工程（结算审核）",
                 "白改黑道路及梧桐大道附属",
                 "合盛路", "合盛路.xlsx")
spec = importlib.util.spec_from_file_location("boq_xlsx", os.path.join(WS, "tools", "engine", "boq_xlsx.py"))
bx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bx)

r = bx.parse(X)
print("ok:", r.get("ok"), "boq_rows:", len(r["boq"]), "sum_amount:", r["checks"]["sum_amount"])
print("checks:", {k: v for k, v in r["checks"].items() if k not in ("bad_price_sample", "bad_code_sample")})
print("sheets:")
for name, rec in r["sheets"].items():
    print("   %-28s %-6s header_row=%s cols=%s" % (name, rec["type"], rec["header_row"], list(rec["cols"])))
print("boq sample:")
for it in r["boq"][:4]:
    print("   ", it["code"], it["name"][:24], it["qty"], it["price"], it["amount"])

# 直接扫措施/规费/税金 sheet 内容
wb = openpyxl.load_workbook(X, data_only=True, read_only=True)
print("\n== 关键词 sheet 前 12 行 ==")
for ws in wb.worksheets:
    title = ws.title
    if not any(k in title for k in ("措施", "规费", "税金", "汇总", "其他项目")):
        continue
    print("##", title, "dims", ws.max_row, "x", ws.max_column)
    for row in ws.iter_rows(min_row=1, max_row=min(12, ws.max_row), values_only=True):
        cells = [str(c)[:22] for c in row if c not in (None, "")]
        if cells:
            print("   ", " | ".join(cells))
wb.close()
