# -*- coding: utf-8 -*-
"""P0 任务3：XML 型 GSP（GSPModel 自描述表模型）解析出 schema + 行数 + 样例。"""
import os, re, glob, collections, xml.etree.ElementTree as ET

OUTX = r"D:\dsh\计价软件\out\xml"
OUT = r"D:\dsh\计价软件\out"
REC = r"D:\dsh\计价软件\_recon"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def q(tag):
    return tag.split("}")[-1]

def summarize(path, name):
    try:
        tree = ET.parse(path)
    except Exception as e:
        return "XML 解析失败: %s" % e
    root = tree.getroot()
    tables = []
    for tbl in root.iter():
        if q(tbl.tag) != "Table":
            continue
        tname = None
        fields = []
        rows = 0
        for ch in tbl.iter():
            t = q(ch.tag)
            if t == "TableName" and tname is None:
                tname = (ch.text or "").strip()
            elif t == "FieldName":
                fields.append((ch.text or "").strip())
            elif t in ("Row", "Record", "Item"):
                rows += 1
        tables.append((tname, fields, rows))
    return root, tables

targets = ["GTJBQRulesData.xml", "GTJBQRulesData_1.xml", "费率文件_增值税_18清单.xml",
           "费率文件_简易计税_18清单.xml", "费用项字典.xml", "查询内容指引.xml",
           "查询参数指引.xml", "NormItemLink.xml", "ConcreteNormLink.xml"]
p("########## A. XML 型 GSP 表模型概览")
for t in targets:
    fp = os.path.join(OUTX, t)
    if not os.path.exists(fp):
        continue
    r = summarize(fp, t)
    if isinstance(r, str):
        p("  %-34s %s" % (t, r)); continue
    root, tables = r
    real = [x for x in tables if x[1]]
    p("  %-34s 根=%-10s Table 元素=%-3d 带字段的 Table=%-3d 总字段数=%d" % (
        t, q(root.tag), len(tables), len(real), sum(len(x[1]) for x in tables)))
    for tname, fields, rows in real[:6]:
        p("      table=%-26s 字段(%d)=%s%s" % (tname or "?", len(fields), ",".join(fields[:14]),
                                               "" if len(fields) <= 14 else ",..."))

# 详细拆最大的一张表
p("")
p("########## B. 明细：13清单计算规则 GTJBQRulesData.xml")
fp = os.path.join(OUTX, "GTJBQRulesData_1.xml")
tree = ET.parse(fp)
root = tree.getroot()
tabs = [e for e in root.iter() if q(e.tag) == "Table"]
p("  Table 数 = %d" % len(tabs))
for tbl in tabs[:4]:
    tname = ""
    fields = []
    for ch in tbl.iter():
        t = q(ch.tag)
        if t == "TableName" and not tname:
            tname = (ch.text or "").strip()
        elif t == "FieldName":
            fields.append((ch.text or "").strip())
    p("  -- Table %r 字段=%s" % (tname, fields))
    # 打印该表内的行
    rows = [e for e in tbl.iter() if q(e.tag) in ("Row", "Record", "Item")]
    p("     行数=%d" % len(rows))
    for r0 in rows[:2]:
        vals = []
        for ch in r0:
            vals.append("%s=%r" % (q(ch.tag), (ch.text or "").strip()[:40]))
        p("     " + " | ".join(vals[:10]))

p("")
p("########## C. HistorySpecData.GSP（GBQ7 自带 schema）全文摘录")
hp = os.path.join(REC, "gbq7", "模板工程_一般计税", "HistorySpecData.GSP")
if os.path.exists(hp):
    txt = open(hp, "rb").read().decode("utf-8", "replace")
    p("  字节数=%d" % len(txt.encode("utf-8")))
    # 提取表名/字段名
    tn = re.findall(r"<a:TableName>([^<]+)</a:TableName>", txt)
    fn = re.findall(r"<a:FieldName>([^<]+)</a:FieldName>", txt)
    p("  TableName = %s" % tn)
    p("  FieldName = %s" % fn)

open(os.path.join(OUT, "xml_gsp_schema.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten out/xml_gsp_schema.txt")
