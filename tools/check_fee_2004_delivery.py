# -*- coding: utf-8 -*-
"""交付核验：out\\取费程序_江西2004.csv 是否到位、清单计价 69 个覆盖、二进制清单。"""
import os, csv, datetime
from collections import Counter

OD = r"D:\dsh\计价软件\out"
p = os.path.join(OD, "取费程序_江西2004.csv")
print("== 文件")
print("   存在:", os.path.exists(p))
print("   字节:", os.path.getsize(p))
print("   修改时间:", datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M:%S"))
with open(p, encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))
print("   行数:", len(rows), " 列数:", len(rows[0]))

print("")
print("== 清单计价\\费用文件（Chief 要求先做的 69 个）")
cj = [r for r in rows if r["__file"].startswith("清单计价__费用文件")]
files_cj = set(r["__file"] for r in cj)
print("   文件数:", len(files_cj), " 记录:", len(cj))
print("   表:", dict(Counter(r["__table"] for r in cj)))

print("")
print("== 工料法\\费用文件")
gl = [r for r in rows if r["__file"].startswith("定额计价工料法__费用文件")]
print("   文件数:", len(set(r["__file"] for r in gl)), " 记录:", len(gl))

print("")
print("== 单价构成")
dj = [r for r in rows if r["__file"].startswith("清单计价__单价构成")]
print("   文件数:", len(set(r["__file"] for r in dj)), " 记录:", len(dj))

print("")
print("== MD 未抽清单里的加密/非标准（前 6）")
md = os.path.join(OD, "取费程序_江西2004.md")
txt = open(md, encoding="utf-8").read()
seg = txt.split("### 未抽")[1].split("## 1.")[0]
lines = [l for l in seg.splitlines() if l.startswith("| `")]
print("   未抽总数:", len(lines))
for l in lines[:6]:
    print("   ", l[:120])
