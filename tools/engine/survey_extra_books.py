# -*- coding: utf-8 -*-
"""补充抽取：samples\\白改黑 与 nas_xlsx 里 安装/市政 书的表-09 配对，统计专业覆盖。"""
import os
import sys

sys.path.insert(0, r"D:\dsh\计价软件")
sys.path.insert(0, r"D:\dsh\计价软件\_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
from tools.engine import extract_nas_pairs as E  # noqa: E402

DIRS = [r"D:\dsh\计价软件\samples\白改黑", r"D:\dsh\计价软件\_tmp\nas_xlsx"]
books = []
for d in DIRS:
    for root, _dirs, files in os.walk(d):
        for fn in sorted(files):
            if fn.lower().endswith(".xlsx"):
                books.append(os.path.join(root, fn))

stats = {"books": 0, "pairs": 0, "bills": set(), "pref": {}}
for p in books:
    try:
        pairs = E.pairs_from_book(p)
    except Exception:
        continue
    if not pairs:
        continue
    stats["books"] += 1
    stats["pairs"] += len(pairs)
    for code, quota, name, qty in pairs:
        stats["bills"].add(code)
        pref = code[:2]
        stats["pref"][pref] = stats["pref"].get(pref, 0) + 1
print(f"书 {len(books)} 本，有配对 {stats['books']} 本，配对 {stats['pairs']} 条，清单 {len(stats['bills'])} 条")
print("按专业前缀：", sorted(stats["pref"].items(), key=lambda x: -x[1])[:8])
