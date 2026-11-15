# -*- coding: utf-8 -*-
"""解析江西电子标书交换标准 XSD + XML2GSP 映射(.gxt)，产出字段清单与映射表。"""
import os, re, csv, collections, xml.etree.ElementTree as ET

B = r"D:\Program Files\Glodon\GCCP\7.0-X64\Construction\Regions\JiangXi\GYS\BidderChecker"
XSD_D = os.path.join(B, "接口标准文件")
GXT_D = os.path.join(B, "Configs", "电子标书", "24清单招投标接口V4_0")
OD = r"D:\dsh\计价软件\out"
REC = r"D:\dsh\计价软件\_recon"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def head(path, n=160):
    d = open(path, "rb").read(n)
    return d

p("########## A. 文件头形态")
for d in [XSD_D, GXT_D]:
    for fn in sorted(os.listdir(d))[:6]:
        fp = os.path.join(d, fn)
        if not os.path.isfile(fp):
            continue
        h = head(fp)
        p("  %-52s %8d  %s" % (fn, os.path.getsize(fp), h[:60]))

p("")
p("########## B. XSD 结构")
for fn in sorted(os.listdir(XSD_D)):
    if not fn.lower().endswith(".xsd"):
        continue
    fp = os.path.join(XSD_D, fn)
    d = open(fp, "rb").read()
    txt = d.decode("utf-8", "replace")
    root = re.search(r"<xs:schema|<xsd:schema|<schema", txt)
    # 用 ElementTree 统计
    try:
        tree = ET.parse(fp)
        r = tree.getroot()
        els = [e for e in r.iter() if e.tag.split("}")[-1] == "element"]
        ats = [e for e in r.iter() if e.tag.split("}")[-1] == "attribute"]
        cts = [e for e in r.iter() if e.tag.split("}")[-1] == "complexType"]
        sts = [e for e in r.iter() if e.tag.split("}")[-1] == "simpleType"]
        p("  %-52s element=%-5d attr=%-4d complexType=%-4d simpleType=%-3d" % (fn, len(els), len(ats), len(cts), len(sts)))
        # 顶层声明元素
        top = [e.get("name") for e in els if e.get("name") and e.getparent() is None] if hasattr(els[0], "getparent") else []
        names = [e.get("name") for e in els if e.get("name")][:15]
        p("      element 名前 15: %s" % names)
    except Exception as ex:
        p("  %-52s XML 解析失败 %s" % (fn, ex))

p("")
p("########## C. .gxt 形态与内容")
for fn in ["XML2GSP_单位工程.gxt", "GSP2XML_单位工程.gxt"]:
    fp = os.path.join(GXT_D, fn)
    if not os.path.exists(fp):
        continue
    d = open(fp, "rb").read()
    p("")
    p("  === %s  %d 字节" % (fn, len(d)))
    p("    头 120B = %r" % d[:120])
    txt = d.decode("utf-8", "replace")
    tags = collections.Counter(re.findall(r"<([A-Za-z_][\w.:-]*)", txt))
    p("    标签 top8 = %s" % tags.most_common(8))
    # 找映射行样式
    lines = [x for x in txt.splitlines() if x.strip()][:8]
    for x in lines:
        p("    | " + x[:150])

open(os.path.join(REC, "jx_xml_interface.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten jx_xml_interface.txt")
