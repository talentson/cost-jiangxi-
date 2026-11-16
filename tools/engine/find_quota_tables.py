# -*- coding: utf-8 -*-
"""找「定额」表：CSV 看表头，XLSX 看 sheet 表头，须含 定额编号 + 基价/人工费。"""
import csv
import io
import os
import sys

sys.path.insert(0, r"D:\dsh\计价软件\_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
import openpyxl  # noqa: E402
import xlrd  # noqa: E402

ROOTS = [r"D:\工作", r"D:\dsh", r"D:\文档", r"C:\Users\admin\Documents", r"C:\Users\admin\Desktop"]
KEYS = ("定额编号", "基价")
SKIP = ("node_modules", "__pycache__", "_pylibs", ".git", "_tmp", "审计项目", "问题清单")

hits = []
for root in ROOTS:
    if not os.path.isdir(root):
        continue
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if not any(s in d for s in SKIP)]
        for fn in fns:
            low = fn.lower()
            if not low.endswith((".csv", ".xlsx", ".xls")):
                continue
            p = os.path.join(dp, fn)
            try:
                if os.path.getsize(p) > 120 * 1024 * 1024:
                    continue
            except OSError:
                continue
            try:
                if low.endswith(".csv"):
                    with io.open(p, encoding="utf-8-sig", errors="replace") as fh:
                        head = next(csv.reader(fh), [])
                    if all(k in " ".join(head) for k in KEYS):
                        hits.append((p, "csv", len(head)))
                elif low.endswith(".xlsx"):
                    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
                    for sn in wb.sheetnames:
                        ws = wb[sn]
                        cells = []
                        for row in ws.iter_rows(min_row=1, max_row=4, values_only=True):
                            cells += [("" if v is None else str(v)) for v in row]
                        text = " ".join(cells)
                        if all(k in text for k in KEYS):
                            hits.append((p, sn, ws.max_row))
                            break
                    wb.close()
                else:
                    book = xlrd.open_workbook(p, on_demand=True)
                    for sn in book.sheet_names():
                        sh = book.sheet_by_name(sn)
                        cells = []
                        for r in range(min(4, sh.nrows)):
                            cells += [str(v) for v in sh.row_values(r)]
                        if all(k in " ".join(cells) for k in KEYS):
                            hits.append((p, sn, sh.nrows))
                            break
                    book.release_resources()
            except Exception:
                continue

print("命中", len(hits))
for p, sn, rows in sorted(hits, key=lambda x: -os.path.getsize(x[0])):
    print("%8.2f MB  %-6s %6s 行  %s" % (os.path.getsize(p) / 1e6, sn, rows, p))
