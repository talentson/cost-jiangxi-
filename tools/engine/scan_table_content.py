# -*- coding: utf-8 -*-
"""内容级搜索：打开 xlsx/xls/csv 看表名/表头，找「清单/定额」表；输出 JSON + 紧凑清单。"""
import csv
import io
import json
import os
import sys

sys.path.insert(0, r"D:\dsh\计价软件\_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
import openpyxl  # noqa: E402
import xlrd  # noqa: E402

ROOTS = [
    r"D:\工作", r"D:\dsh\计价软件\samples", r"D:\文档",
    r"C:\Users\admin\Documents", r"C:\Users\admin\Desktop", r"C:\Users\admin\Downloads",
]
SKIP_DIR = ("node_modules", "__pycache__", ".git", "_tmp", "_pylibs", "_pylibs2",
            "_lo_profile", "审计项目", "问题清单", "归档", "旧版", "备份")
NAME_SKIP = ("问题清单", "审计问题", "台账", "自检", "离群", "报告")
KEYS = ("项目编码", "清单编码", "定额编号", "定额名称", "综合单价", "消耗量",
        "材料编码", "计量单位", "项目特征", "工程量计算规则")

hits = []
scanned = 0
for root in ROOTS:
    if not os.path.isdir(root):
        continue
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if not any(s in d for s in SKIP_DIR)]
        for fn in fns:
            low = fn.lower()
            if not low.endswith((".xlsx", ".xls", ".csv")):
                continue
            if any(s in fn for s in NAME_SKIP):
                continue
            p = os.path.join(dp, fn)
            try:
                if os.path.getsize(p) > 80 * 1024 * 1024:
                    continue
            except OSError:
                continue
            scanned += 1
            try:
                found = []
                if low.endswith(".xlsx"):
                    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
                    for sn in wb.sheetnames:
                        ws = wb[sn]
                        head = []
                        for row in ws.iter_rows(min_row=1, max_row=8, values_only=True):
                            head += [("" if v is None else str(v)) for v in row]
                        text = sn + " " + " ".join(head)
                        if any(k in text for k in KEYS):
                            found.append([sn, ws.max_row, ws.max_column])
                    wb.close()
                elif low.endswith(".xls"):
                    book = xlrd.open_workbook(p, on_demand=True)
                    for sn in book.sheet_names():
                        sh = book.sheet_by_name(sn)
                        head = []
                        for r in range(min(8, sh.nrows)):
                            head += [str(v) for v in sh.row_values(r)]
                        text = sn + " " + " ".join(head)
                        if any(k in text for k in KEYS):
                            found.append([sn, sh.nrows, sh.ncols])
                    book.release_resources()
                else:
                    with io.open(p, encoding="utf-8-sig", errors="replace") as fh:
                        rd = csv.reader(fh)
                        head = next(rd, [])
                    if any(k in " ".join(head) for k in KEYS):
                        found.append(["(csv)", 0, len(head)])
                if found:
                    hits.append([p, found])
            except Exception:
                continue

out = r"D:\dsh\计价软件\out\清单定额_内容级搜索_20261115.json"
json.dump([{"file": p, "sheets": f} for p, f in hits], open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("扫描文件:", scanned, "命中:", len(hits), "->", out)
for p, found in sorted(hits, key=lambda x: -os.path.getsize(x[0])):
    print("HIT %-96s %s" % (p, [s[0] for s in found][:5]))
