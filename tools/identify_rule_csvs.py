# -*- coding: utf-8 -*-
"""查清 gsp_24清单_工程量计算规则_0.csv 的真实身份：清单规则 还是 定额计算规则？"""
import os, csv, re, collections

OD = r"D:\dsh\计价软件\out"
F = os.path.join(OD, "gsp_24清单_工程量计算规则_0.csv")
G = os.path.join(OD, "gsp_13清单_工程量计算规则_0.csv")

for label, path in [("2024那份", F), ("2013那份", G)]:
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig", newline="")))
    print("== %s  %d 行  字段=%s" % (label, len(rows), list(rows[0].keys())))
    code9 = sum(1 for r in rows if re.fullmatch(r"\d{9}", r.get("Code", "")))
    code_quota = sum(1 for r in rows if re.fullmatch(r"\d+-\d+", r.get("Code", "") or r.get("GTJBQItemRulesDataID", "")))
    codes = collections.Counter((r.get("Code") or "")[:2] for r in rows)
    dbids = collections.Counter(r.get("DBID", "") for r in rows)
    print("   Code 为 9 位清单编码 = %d（%.1f%%）" % (code9, 100.0 * code9 / len(rows)))
    print("   Code 前 2 位分布 top8 = %s" % codes.most_common(8))
    print("   DBID 分布 top10 = %s" % dbids.most_common(10))
    print("   样本 3 行：")
    for r in rows[:3]:
        print("     Code=%-10s DBID=%-6s Trade=%-8s Desc=%s" % (
            r.get("Code", "")[:10], r.get("DBID", ""), (r.get("Trade") or "")[:8],
            (r.get("Description") or "")[:30]))
    print("")
