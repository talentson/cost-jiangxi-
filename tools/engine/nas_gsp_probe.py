# -*- coding: utf-8 -*-
"""看 zip 内 Overview.ini / Config.ini / GBQ.GSP 的可读性与是否含表-09。只读。"""
import csv, sys, zipfile
sys.stdout.reconfigure(encoding="utf-8")
rows = list(csv.DictReader(open(r"D:\dsh\计价软件\_tmp\nas_books.csv", encoding="utf-8-sig")))
p = rows[1]["path"]
print("样本：", p)
z = zipfile.ZipFile(p)
for name in z.namelist():
    data = z.read(name)
    txt = None
    for enc in ("utf-8", "gbk", "utf-16le"):
        try:
            txt = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    printable = sum(1 for b in data[:400] if 32 <= b < 127 or b >= 0x80)
    print("\n-- %s  %d bytes  可解码=%s  head=%s" % (name, len(data), bool(txt), data[:24].hex()))
    if txt and printable > 100:
        print(txt[:600].replace("\r", ""))
z.close()
