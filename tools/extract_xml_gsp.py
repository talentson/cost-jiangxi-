# -*- coding: utf-8 -*-
"""XML 型 GSP（GSPModel 自描述表模型）→ CSV。

结构（实测 out/xml/GTJBQRulesData_1.xml）：
  <GSPModel><c:Databases><o:Database><c:Tables><o:Table>
      <o:TableSchema><c:FieldSchemas>
          <o:FieldSchema FieldKind="2"><a:FieldName>Code</a:FieldName>
              <a:DisplayName>清单编码</a:DisplayName><a:DataType>2</a:DataType></o:FieldSchema>...
      <o:TableData><o:Record>0,1723,'土石方工程','010101001',... </o:Record>...
"""
import os, csv, glob, re, io, xml.etree.ElementTree as ET

OUTX = r"D:\dsh\计价软件\out\xml"
OUT = r"D:\dsh\计价软件\out"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def q(tag):
    return tag.split("}")[-1]

def parse_gspmodel(path):
    root = ET.parse(path).getroot()
    out = []
    for tbl in root.iter():
        if q(tbl.tag) != "Table":
            continue
        fields, disp = [], []
        tname = ""
        for e in tbl.iter():
            t = q(e.tag)
            if t == "TableName" and not tname:
                tname = (e.text or "").strip()
            elif t == "FieldName":
                fields.append((e.text or "").strip())
            elif t == "DisplayName":
                disp.append((e.text or "").strip())
        recs = []
        for e in tbl.iter():
            if q(e.tag) == "Record" and e.text:
                txt = e.text
                try:
                    row = next(csv.reader(io.StringIO(txt), quotechar="'"))
                except Exception:
                    row = txt.split(",")
                recs.append(row)
        out.append({"table": tname, "fields": fields, "disp": disp, "rows": recs})
    return out

names = {
    "GTJBQRulesData_1.xml": "13清单_工程量计算规则",
    "GTJBQRulesData.xml": "24清单_工程量计算规则",
    "GTJBQRulesData_2.xml": "清单计算规则_副本",
    "费率文件_增值税_18清单.xml": "费率_增值税_18清单",
    "费率文件_简易计税_18清单.xml": "费率_简易计税_18清单",
    "费率文件_增值税.xml": "费率_增值税_14",
    "费率文件_简易计税.xml": "费率_简易计税_14",
    "费用项字典.xml": "费用项字典",
    "查询内容指引.xml": "清单内容指引",
    "查询参数指引.xml": "清单参数指引",
    "NormItemLink.xml": "定额子目关联",
    "ConcreteNormLink.xml": "混凝土子目关联",
}

p("## XML 型 GSP → CSV")
summary = []
for fn, label in names.items():
    fp = os.path.join(OUTX, fn)
    if not os.path.exists(fp):
        continue
    try:
        tables = parse_gspmodel(fp)
    except Exception as e:
        p("- %-28s XML 解析失败: %s" % (fn, e)); continue
    for i, t in enumerate(tables):
        if not t["rows"]:
            continue
        flds = t["fields"] or ["f%d" % k for k in range(len(t["rows"][0]))]
        op = os.path.join(OUT, "gsp_%s_%d.csv" % (label, i))
        with open(op, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(flds)
            for r in t["rows"]:
                w.writerow(r)
        ncol = len(t["rows"][0])
        bad = sum(1 for r in t["rows"] if len(r) != len(flds))
        summary.append((label, i, len(t["rows"]), len(flds), ncol, bad, op))
        p("- %-28s 表%d 行=%-5d 字段=%-3d 首行列数=%-3d 列数不符=%-3d -> %s" % (
            label, i, len(t["rows"]), len(flds), ncol, bad, os.path.basename(op)))

p("")
p("## 合计")
p("- 输出 CSV %d 个，总行数 %d" % (len(summary), sum(s[2] for s in summary)))

open(os.path.join(OUT, "xml_gsp_csv报告.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten out/xml_gsp_csv报告.txt")
