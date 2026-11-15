# -*- coding: utf-8 -*-
"""盘点计价数据交付的江西交换标准（XSD/.gxt）能给我什么：表名、节点树、费用属性、XSD 字段清单。"""
import csv
import io
import pathlib
import sys
from collections import Counter

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(r"D:\dsh\计价软件")
JX = BASE / "out" / "jx_interface"

node = list(csv.DictReader(open(JX / "映射_NodeRule.csv", encoding="utf-8-sig")))
attr = list(csv.DictReader(open(JX / "映射_AttributeRule.csv", encoding="utf-8-sig")))
print("NodeRule", len(node), "AttributeRule", len(attr))

print("\n== 版本 ==")
for k, v in Counter(r["版本"] for r in node).most_common():
    print("  ", k, v)

print("\n== GSP 表（34 个？）==")
tabs = sorted({r["GSP表"] for r in node})
print("  去重表数:", len(tabs))
for t in tabs:
    print("   ", t)
print("\n  GSP库:", sorted({r["GSP库"] for r in node}))

print("\n== 单位工程下的节点树（GSP2XML 单位工程）==")
seen = set()
for r in node:
    if "单位工程" not in r["文件"]:
        continue
    key = (r["XML节点"], r["祖先路径"])
    if key in seen:
        continue
    seen.add(key)
    print("   %-14s <- %s  [表 %s]" % (r["XML节点"], r["祖先路径"], r["GSP表"]))

print("\n== 费用/汇总类属性（含「费用」或「金额」节点）==")
for r in attr:
    if "费用" in r["XML属性"] or "金额" in r["XML属性"] or "价" in r["XML属性"]:
        print("   %-10s <- %-52s (%s)" % (r["XML属性"], r["源表达式"][:52], r["源类型"]))

print("\n== XSD 字段清单 ==")
rows = list(csv.DictReader(open(JX / "接口XSD_字段清单.csv", encoding="utf-8-sig")))
print("  行数", len(rows), "列", list(rows[0].keys()))
for r in rows[:6]:
    print("   ", {k: r[k] for k in list(rows[0].keys())[:8]})
