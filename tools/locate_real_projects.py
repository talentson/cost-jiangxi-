# -*- coding: utf-8 -*-
"""续：定位 85 个真实工程的真实路径，读 GBQ4 归档注释 / GBQ6 Overview.ini。"""
import os, json, csv, zipfile

OD = r"D:\dsh\计价软件\out"
p = os.path.join(OD, "工程级口径元数据.json")
d = json.load(open(p, encoding="utf-8"))
print("== 前 3 条的 file/src/ext:")
for r in d[:3]:
    print("   ", {k: r.get(k) for k in ("file", "src", "ext", "Version", "TaxMethod")})

csvp = os.path.join(OD, "工程元数据.csv")
if os.path.exists(csvp):
    with open(csvp, encoding="utf-8-sig") as f:
        rd = csv.reader(f)
        hdr = next(rd)
        print("")
        print("== 工程元数据.csv 列数:", len(hdr))
        print("   列名:", hdr)
        rows = list(rd)
        print("   行数:", len(rows))
        for r in rows[:2]:
            print("   样例:", dict(zip(hdr, r)))

# 找出 GBQ4/GBQ6 的真实文件路径
paths = [r.get("src") or r.get("file") for r in d]
paths = [x for x in paths if x]
print("")
print("== 样本路径去重前 5:", paths[:5])
exist = [x for x in paths if x and os.path.exists(x)]
print("== 路径存在:", len(exist), "/", len(paths))
