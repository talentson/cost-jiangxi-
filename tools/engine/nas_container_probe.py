# -*- coding: utf-8 -*-
"""看几个计价书的容器形态（magic / 是否 zip / zip 内文件名）。只读。"""
import csv, sys, zipfile
sys.stdout.reconfigure(encoding="utf-8")
rows = list(csv.DictReader(open(r"D:\dsh\计价软件\_tmp\nas_books.csv", encoding="utf-8-sig")))
for r in rows[:6] + [x for x in rows if x["ext"] == ".gbq6"][:3]:
    p = r["path"]
    head = open(p, "rb").read(16)
    isz = zipfile.is_zipfile(p)
    print("%-8s %8.2fMB zip=%-5s head=%s" % (r["ext"], int(r["size"]) / 1e6, isz, head.hex()))
    if isz:
        try:
            z = zipfile.ZipFile(p)
            names = z.namelist()
            print("     entries %d: %s" % (len(names), names[:8]))
            z.close()
        except Exception as e:  # noqa: BLE001
            print("     zip err", e)
