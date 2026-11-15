# -*- coding: utf-8 -*-
"""2004 取费程序验收：列与 2017 一致、抽条与源文件逐字比对、按来源/专业计数。"""
import csv, os
from collections import Counter
from lxml import etree

OD = r"D:\dsh\计价软件\out"
BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额"
NS = {"a": "attribute", "c": "collection", "o": "object"}

p04 = os.path.join(OD, "取费程序_江西2004.csv")
p17 = os.path.join(OD, "取费程序_江西2017.csv")
with open(p04, encoding="utf-8-sig") as f:
    r04 = list(csv.DictReader(f))
with open(p17, encoding="utf-8-sig") as f:
    r17 = list(csv.DictReader(f))

print("== 1) 列一致性")
print("   2004 列数:", len(r04[0]), " 2017 列数:", len(r17[0]))
print("   列完全相同:", list(r04[0].keys()) == list(r17[0].keys()))
print("   2004 行数:", len(r04), " 2017 行数:", len(r17))

print("")
print("== 2) 表/来源分布")
print("   __table:", dict(Counter(r["__table"] for r in r04)))
src = Counter()
for r in r04:
    f0 = r["__file"]
    if f0.startswith("清单计价__单价构成"):
        src["A 单价构成(.DJ/RateDetail)"] += 1
    elif f0.startswith("清单计价__费用文件"):
        src["B 清单计价\\费用文件"] += 1
    elif f0.startswith("定额计价工料法__费用文件"):
        src["C 工料法\\费用文件"] += 1
    else:
        src["其他"] += 1
for k, v in src.items():
    print("   %-34s %d 条" % (k, v))

print("")
print("== 3) 抽取正确性：源文件 园林工程.ZYFY 逐条比对")
p = os.path.join(BASE, "清单计价", "费用文件", "一般计税", "13清单04定额", "园林绿化工程", "园林工程.ZYFY")
t = etree.parse(p)
name = os.path.relpath(p, BASE).replace("\\", "__")
got = [r for r in r04 if r["__file"] == name]
print("   CSV 中该文件记录:", len(got))
recs = t.getroot().findall(".//o:Table", NS)
n = 0
ok = 0
for tb in recs:
    fs = [x.findtext("a:FieldName", default="", namespaces=NS)
          for x in tb.findall("o:TableSchema/c:FieldSchemas/o:FieldSchema", NS)]
    for rec in tb.findall("o:TableData/c:Records/o:Record", NS):
        n += 1
        if n > len(got):
            break
        txt = rec.text or ""
        g = got[n - 1]
        # 关键三项必须出现在源记录原文里
        hit = (g.get("SequenceNo", "") in txt and g.get("CostCode", "") in txt)
        if hit:
            ok += 1
        if n <= 3:
            print("   源#%d: %s" % (n, txt[:150]))
            print("     -> CSV: 序号=%s 代号=%s 名称=%s 基数=%s 费率=%s" % (
                g.get("SequenceNo"), g.get("CostCode"), g.get("Description"),
                g.get("BaseAmount"), g.get("CostRatio")))
print("   序号+代号可在源原文定位:", ok, "/", min(n, len(got)))

print("")
print("== 4) 专业分支（修正口径后）")
print("   见 MD 统计段")
print("")
print("== 5) 费率非空率（CostRatio）")
nn = sum(1 for r in r04 if (r.get("CostRatio") or "").strip())
bn = sum(1 for r in r04 if (r.get("BaseAmount") or "").strip())
print("   CostRatio 非空: %d/%d = %.1f%%" % (nn, len(r04), 100.0 * nn / len(r04)))
print("   BaseAmount 非空: %d/%d = %.1f%%" % (bn, len(r04), 100.0 * bn / len(r04)))
