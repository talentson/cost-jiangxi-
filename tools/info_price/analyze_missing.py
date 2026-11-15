# -*- coding: utf-8 -*-
"""分析 CSV 缺单位/缺规格的行分布（按页/按分节），定位是源表缺还是解析缺。
用法：python analyze_missing.py <csv>"""
import csv, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8-sig")))
print("行 %d" % len(rows))
mu = [r for r in rows if not r["单位"]]
ms = [r for r in rows if not r["规格型号"]]
print("缺单位 %d（%.1f%%），缺规格 %d（%.1f%%）" %
      (len(mu), 100.0 * len(mu) / len(rows), len(ms), 100.0 * len(ms) / len(rows)))
print("\n缺单位按页 top12：", Counter(r["页码"] for r in mu).most_common(12))
print("缺单位按城市：", Counter(r["城市"] for r in mu).most_common(8))
print("缺单位按备注：", Counter(r["备注"] for r in mu).most_common(6))
print("\n缺规格按页 top12：", Counter(r["页码"] for r in ms).most_common(12))
print("缺规格按分节 top10：")
for k, v in Counter(r["分节"] for r in ms).most_common(10):
    print("   %-24s %d" % (k[:24], v))
print("\n示例（缺单位）:")
for r in mu[:6]:
    print("   p%s 序%s %s | %s | %s | %s" % (r["页码"], r["序号"], r["材料名称"][:16], r["规格型号"][:14], r["城市"], r["价格"]))
print("示例（缺规格）:")
for r in ms[:6]:
    print("   p%s 序%s %s | %s | %s | %s" % (r["页码"], r["序号"], r["材料名称"][:16], r["单位"], r["城市"], r["价格"]))
