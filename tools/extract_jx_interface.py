# -*- coding: utf-8 -*-
"""抽取江西电子标书接口：XSD 字段清单 + GSP↔XML 双向映射规则(.gxt)。"""
import os, csv, shutil, collections, xml.etree.ElementTree as ET

B = r"D:\Program Files\Glodon\GCCP\7.0-X64\Construction\Regions\JiangXi\GYS\BidderChecker"
XSD_D = os.path.join(B, "接口标准文件")
GXT_D = os.path.join(B, "Configs", "电子标书", "24清单招投标接口V4_0")
GXT_D2 = os.path.join(B, "Configs", "电子标书", "13清单招投标接口V3_5")
OD = r"D:\dsh\计价软件\out\jx_interface"
REC = r"D:\dsh\计价软件\_recon"
os.makedirs(OD, exist_ok=True)
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def q(t):
    return t.split("}")[-1]

# ---------------- A. XSD ----------------
p("########## A. 接口标准 XSD")
xsds = []
for root, ds, fs in os.walk(XSD_D):
    for f in fs:
        if f.lower().endswith(".xsd"):
            xsds.append(os.path.join(root, f))
p("  XSD 文件数 = %d" % len(xsds))
xsd_out = os.path.join(OD, "xsd")
os.makedirs(xsd_out, exist_ok=True)
for f in xsds:
    rel = os.path.relpath(f, XSD_D)
    safe = rel.replace("\\", "__")
    shutil.copy2(f, os.path.join(xsd_out, safe))
p("  已复制到 %s" % xsd_out)

rows_fields = []
for f in xsds:
    try:
        tree = ET.parse(f)
    except Exception as ex:
        p("  解析失败 %s: %s" % (os.path.basename(f), ex)); continue
    r = tree.getroot()
    els = [e for e in r.iter() if q(e.tag) == "element"]
    ats = [e for e in r.iter() if q(e.tag) == "attribute"]
    cts = [e for e in r.iter() if q(e.tag) == "complexType"]
    p("  %-52s element=%-5d attribute=%-5d complexType=%-4d" % (
        os.path.basename(f), len(els), len(ats), len(cts)))
    for e in els:
        rows_fields.append({"XSD": os.path.basename(f), "类型": "element",
                            "名称": e.get("name") or e.get("ref") or "",
                            "type": e.get("type") or ""})
    for e in ats:
        rows_fields.append({"XSD": os.path.basename(f), "类型": "attribute",
                            "名称": e.get("name") or e.get("ref") or "",
                            "type": e.get("type") or ""})

op = os.path.join(OD, "接口XSD_字段清单.csv")
with open(op, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["XSD", "类型", "名称", "type"])
    w.writeheader()
    for x in rows_fields:
        w.writerow(x)
p("  写出 %s（%d 行）" % (op, len(rows_fields)))

# ---------------- B. .gxt 映射 ----------------
p("")
p("########## B. .gxt 双向映射规则")
gxts = []
for d in (GXT_D, GXT_D2):
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.lower().endswith(".gxt") or ".gxt_" in f.lower():
                gxts.append(os.path.join(d, f))
p("  .gxt 文件数 = %d" % len(gxts))

node_rows, attr_rows, rec_rows, fld_rows = [], [], [], []
for f in gxts:
    try:
        tree = ET.parse(f)
    except Exception as ex:
        p("  解析失败 %s: %s" % (os.path.basename(f), ex)); continue
    r = tree.getroot()
    direction = q(r.tag)
    ver = os.path.basename(os.path.dirname(f))
    fn = os.path.basename(f)
    for e in r.iter():
        t = q(e.tag)
        if t == "NodeRule":
            node_rows.append({"方向": direction, "版本": ver, "文件": fn,
                              "GSP库": e.get("GSPDatabaseName", ""), "GSP表": e.get("GSPTableName", ""),
                              "XML节点": e.get("XMLNodeName", ""), "祖先路径": e.get("AncestorPath", ""),
                              "IsEstiData": e.get("IsEstiData", ""), "Required": e.get("Required", "")})
        elif t == "AttributeRule":
            attr_rows.append({"方向": direction, "版本": ver, "文件": fn,
                              "XML属性": e.get("AttributeName", ""), "源类型": e.get("SourceExprType", ""),
                              "源表达式": e.get("SourceExpr", ""), "NullValue": e.get("NullValue", ""),
                              "IsEstiData": e.get("IsEstiData", "")})
        elif t == "RecordRule":
            rec_rows.append({"方向": direction, "版本": ver, "文件": fn,
                             "XML节点": e.get("XMLNodeName", ""), "GSP库": e.get("GSPDatabaseName", ""),
                             "GSP表": e.get("GSPTableName", ""), "IsEstiData": e.get("IsEstiData", ""),
                             "ImportMode": e.get("ImportMode", "")})
        elif t == "FieldRule":
            fld_rows.append({"方向": direction, "版本": ver, "文件": fn,
                             "源类型": e.get("SourceExprType", ""), "源表达式": e.get("SourceExpr", ""),
                             "目标字段": e.get("DestFieldName", "") or e.get("FieldName", ""),
                             "目标": e.get("DestField", "")})

def wcsv(name, rows):
    if not rows:
        return
    op = os.path.join(OD, name)
    with open(op, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), extrasaction="ignore")
        w.writeheader()
        for x in rows:
            w.writerow(x)
    p("  写出 %-30s %d 行" % (name, len(rows)))

wcsv("映射_NodeRule.csv", node_rows)
wcsv("映射_AttributeRule.csv", attr_rows)
wcsv("映射_RecordRule.csv", rec_rows)
wcsv("映射_FieldRule.csv", fld_rows)

# ---------------- C. 关键统计 ----------------
p("")
p("########## C. 关键统计")
p("  NodeRule 去重 XML 节点 = %d" % len(set(x["XML节点"] for x in node_rows if x["XML节点"])))
p("  NodeRule 去重 GSP 表 = %d: %s" % (
    len(set(x["GSP表"] for x in node_rows if x["GSP表"])),
    sorted(set(x["GSP表"] for x in node_rows if x["GSP表"]))[:24]))
p("  AttributeRule 去重 XML 属性 = %d" % len(set(x["XML属性"] for x in attr_rows if x["XML属性"])))
p("  单位工程 GSP2XML 的 XML 节点（前 40）：")
seen = []
for x in node_rows:
    if x["方向"] == "GSP2XMLTransRule" and "单位工程" in x["文件"] and x["XML节点"] not in seen:
        seen.append(x["XML节点"])
p("    " + ", ".join(seen[:40]))

open(os.path.join(REC, "jx_interface_extract.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten jx_interface_extract.txt")
