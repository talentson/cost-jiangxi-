# -*- coding: utf-8 -*-
"""看 .ZYFY / .FY / 费用项字典.GSP 结构；并比对 清单计价 vs 工料法 两批 ZYFY 是否同一批。"""
import os, hashlib
from collections import Counter
from lxml import etree

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额"
NS = {"a": "attribute", "c": "collection", "o": "object"}


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def tables(p):
    t = etree.parse(p)
    out = []
    for tb in t.getroot().findall(".//o:Table", NS):
        nm = tb.findtext("o:TableSchema/a:Name", default="", namespaces=NS)
        nrec = len(tb.findall("o:TableData/c:Records/o:Record", NS))
        out.append((nm, nrec))
    return out


print("== 1) 清单计价 vs 工料法 的 ZYFY 是否同一批")
a = {}
b = {}
for sub, d in (("清单计价", a), ("定额计价工料法", b)):
    root = os.path.join(BASE, sub, "费用文件")
    for dp, dns, fns in os.walk(root):
        for f in fns:
            if f.upper().endswith(".ZYFY"):
                rel = os.path.relpath(os.path.join(dp, f), root)
                d[rel] = md5(os.path.join(dp, f))
print("   清单计价 ZYFY:", len(a), " 工料法 ZYFY:", len(b))
print("   同名同哈希:", sum(1 for k in a if k in b and a[k] == b[k]))
print("   同名异哈希:", sum(1 for k in a if k in b and a[k] != b[k]))
print("   仅清单计价有:", len([k for k in a if k not in b]), " 仅工料法有:", len([k for k in b if k not in a]))

print("")
print("== 2) 三类样本的结构（表名 + 记录数）")
samples = [
    os.path.join(BASE, "清单计价", "单价构成", "增值税", "13清单04定额", "一般计税", "建筑装饰工程", "建筑工程.DJ"),
    os.path.join(BASE, "清单计价", "费用文件", "一般计税", "13清单04定额", "园林绿化工程", "园林工程.ZYFY"),
    os.path.join(BASE, "清单计价", "费用文件", "一般计税", "13清单04定额", "多专业汇总.FY"),
    os.path.join(BASE, "定额计价工料法", "费用文件", "费用项字典.GSP"),
]
for p in samples:
    if not os.path.exists(p):
        print("   !! 缺", p); continue
    print("   ---", os.path.basename(p), os.path.getsize(p), "B")
    try:
        for nm, n in tables(p):
            print("       table=%-22s records=%d" % (nm, n))
    except Exception as e:
        print("       解析失败:", e)

print("")
print("== 3) .ZYFY 首个 Record 原文（前 900 字符）")
p = os.path.join(BASE, "清单计价", "费用文件", "一般计税", "13清单04定额", "园林绿化工程", "园林工程.ZYFY")
t = etree.parse(p)
for tb in t.getroot().findall(".//o:Table", NS)[:2]:
    nm = tb.findtext("o:TableSchema/a:Name", default="", namespaces=NS)
    print("   [table %s] fields:" % nm)
    print("     ", [fs.findtext("a:FieldName", default="", namespaces=NS)
                    for fs in tb.findall("o:TableSchema/c:FieldSchemas/o:FieldSchema", NS)])
    recs = tb.findall("o:TableData/c:Records/o:Record", NS)
    for r in recs[:2]:
        print("     REC:", (r.text or "")[:600])
