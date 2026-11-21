# -*- coding: utf-8 -*-
"""只读盘点 NAS 上的 Excel 导出件（.xls/.xlsx），用于找表-09 导出。"""
import csv, os, sys, time
ROOT = r"\\DXP4800-3B0F\personal_folder\工作空间"
OUT = r"D:\dsh\计价软件\_tmp\nas_xls.csv"
rows = []
t0 = time.time()
for dp, dns, fns in os.walk(ROOT):
    dns[:] = [d for d in dns if not d.startswith(".") and d.lower() not in ("$recycle.bin", "system volume information")]
    for fn in fns:
        ext = os.path.splitext(fn)[1].lower()
        if ext in (".xls", ".xlsx", ".xlsm"):
            p = os.path.join(dp, fn)
            try:
                st = os.stat(p)
            except OSError:
                continue
            rows.append([p, ext, st.st_size])
    if len(rows) and len(rows) % 200 == 0:
        print("... %d（%.0fs）" % (len(rows), time.time() - t0), flush=True)
with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh); w.writerow(["path", "ext", "size"]); w.writerows(rows)
print("共 %d 个 Excel -> %s（%.0fs）" % (len(rows), OUT, time.time() - t0))
