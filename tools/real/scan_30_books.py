# -*- coding: utf-8 -*-
"""清点 samples\\白改黑 下全部工作簿：哪些有 表-04 / 【费1】/ 一~七，逐本分类。"""
import os, glob
from openpyxl import load_workbook

BASE = r"D:\dsh\计价软件\samples\白改黑"
files = []
for dp, dns, fns in os.walk(BASE):
    for f in fns:
        if f.lower().endswith((".xlsx", ".xls")) and not f.startswith("~$"):
            files.append(os.path.join(dp, f))
print("工作簿总数:", len(files))
print("")
cls = {"表-04": 0, "【费1】": 0, "两者都无": 0, "打不开": 0}
for p in sorted(files):
    rel = os.path.relpath(p, BASE)
    if not p.lower().endswith(".xlsx"):
        print("  [xls] %s" % rel)
        continue
    try:
        wb = load_workbook(p, data_only=True, read_only=True)
        sns = wb.sheetnames
        has04 = any("表-04" in s for s in sns)
        hasF1 = any("费1" in s for s in sns)
        tag = "表-04" if has04 else ("【费1】" if hasF1 else "两者都无")
        cls[tag] = cls.get(tag, 0) + 1
        print("  [%s] %-70s %s" % (tag, rel[-70:], "|".join(sns)[:60]))
        wb.close()
    except Exception as e:
        cls["打不开"] += 1
        print("  [打不开] %s : %s" % (rel, str(e)[:60]))
print("")
print("分类:", cls)
