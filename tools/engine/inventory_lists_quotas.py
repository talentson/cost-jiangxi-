# -*- coding: utf-8 -*-
"""盘点本机已有的「清单/定额」提取件（csv/xlsx）：路径、行数、表头/表名。"""
import csv
import glob
import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
import openpyxl  # noqa: E402

ROOTS = [
    r"D:\dsh\计价软件\out",
    r"D:\dsh\计价软件\samples",
    r"D:\dsh\计价软件\release\out",
    r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out",
]
PAT = ("清单", "定额", "消耗量", "材料价格库", "单位继承", "取费程序", "人材机")

seen = set()
items = []
for root in ROOTS:
    for dp, dn, fns in os.walk(root):
        if any(k in dp for k in ("_tmp", "_pylibs", "__pycache__", "信息价\\_gate")):
            continue
        for fn in fns:
            low = fn.lower()
            if not low.endswith((".csv", ".xlsx", ".xls")):
                continue
            if not any(k in fn for k in PAT):
                continue
            p = os.path.join(dp, fn)
            if p in seen:
                continue
            seen.add(p)
            items.append(p)

print("命中文件:", len(items))
print()
for p in sorted(items, key=lambda x: -os.path.getsize(x)):
    size = os.path.getsize(p) / 1e6
    info = ""
    try:
        if p.lower().endswith(".csv"):
            with io.open(p, encoding="utf-8-sig", errors="replace") as f:
                head = f.readline().strip()[:160]
                n = sum(1 for _ in f)
            info = "csv %d 行 | 头: %s" % (n, head)
        elif p.lower().endswith(".xlsx"):
            wb = openpyxl.load_workbook(p, read_only=True)
            info = "xlsx " + " ; ".join("%s(%dx%d)" % (s, wb[s].max_row, wb[s].max_column) for s in wb.sheetnames[:6])
            wb.close()
        else:
            info = "xls（未读）"
    except Exception as e:
        info = "读取失败: " + str(e)[:60]
    print("%7.2f MB  %-58s  %s" % (size, p.replace("C:\\Users\\admin\\Documents\\deepseek-harness\\default-workspace\\", "~\\"), info))
