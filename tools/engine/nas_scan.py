# -*- coding: utf-8 -*-
"""只读盘点 NAS 上的计价书文件（GBQ/GZB 等），输出清单 CSV。

用法：python nas_scan.py <root> <out.csv>
不修改 NAS，不碰仓库源码。
"""
import csv, os, sys, time

ROOT = sys.argv[1] if len(sys.argv) > 1 else r"\\DXP4800-3B0F\personal_folder\工作空间"
OUT = sys.argv[2] if len(sys.argv) > 2 else r"D:\dsh\计价软件\_tmp\nas_books.csv"
EXTS = {".gbq4", ".gbq5", ".gbq6", ".gbq7", ".gbq", ".gzb4", ".gzb5", ".gzb",
        ".gcf4", ".gcf5", ".gcf", ".gbk", ".gsp"}

rows = []
t0 = time.time()
for dp, dns, fns in os.walk(ROOT):
    # 跳过明显的系统目录
    dns[:] = [d for d in dns if not d.startswith(".") and d.lower() not in ("$recycle.bin", "system volume information")]
    for fn in fns:
        ext = os.path.splitext(fn)[1].lower()
        if ext in EXTS:
            p = os.path.join(dp, fn)
            try:
                st = os.stat(p)
            except OSError:
                continue
            rows.append([p, os.path.splitext(fn)[1].lower(), st.st_size,
                         time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))])
    if len(rows) % 50 == 0 and len(rows):
        print("... %d 个（%.0fs）" % (len(rows), time.time() - t0), flush=True)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["path", "ext", "size", "mtime"])
    w.writerows(rows)
print("共 %d 个计价书文件 -> %s（耗时 %.0fs）" % (len(rows), OUT, time.time() - t0))
