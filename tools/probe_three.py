# -*- coding: utf-8 -*-
"""三查：① 两套模板源表里有没有定额子目/含量 ② .jgs 材料价格库清点 ③ 40# 七本对账表。"""
import os
import re
import csv
import glob
from openpyxl import load_workbook

ROOT = r"D:\dsh\计价软件"
SETTLE = os.path.join(ROOT, "samples", "白改黑", "高新区航空小镇基础设施一期工程（结算审核）",
                      "白改黑道路及梧桐大道附属")
AUDIT = os.path.join(ROOT, "samples", "白改黑",
                     "1、高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核书）",
                     "高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程")
SJMS = r"D:\工作\sjms2010"

CODE_RE = re.compile(r"^[A-Z]{0,2}\d{1,2}[-－]\d{1,4}([×x*]\S{0,6})?(换)?$")
KW = ("定额", "子目", "含量", "消耗量", "定额编号")

print("== 1) 源表扫描：找「定额子目 / 含量」")
for tmpl, base, kw in (("结算审核版 表-08", SETTLE, "表-08"), ("审核书版 分部1", AUDIT, "分部1")):
    print("")
    print("  --", tmpl)
    files = []
    for d in sorted(os.listdir(base)):
        p = os.path.join(base, d)
        if not os.path.isdir(p):
            continue
        x = glob.glob(os.path.join(p, "*.xlsx"))
        if x:
            files.append(x[0])
    print("     文件数:", len(files))
    tot_hit_code = tot_kw = 0
    sample_kw = []
    for fp in files:
        wb = load_workbook(fp, data_only=True)
        sn = [s for s in wb.sheetnames if kw in s]
        if not sn:
            wb.close(); continue
        ws = wb[sn[0]]
        hit_code = hit_kw = 0
        for row in ws.iter_rows(values_only=True):
            for v in row:
                if v is None:
                    continue
                t = str(v).strip()
                if CODE_RE.match(t):
                    hit_code += 1
                if any(k in t for k in KW):
                    hit_kw += 1
                    if len(sample_kw) < 6:
                        sample_kw.append((os.path.basename(fp), t[:40]))
        wb.close()
        tot_hit_code += hit_code
        tot_kw += hit_kw
    print("     形如定额编号的单元格: %d ；含关键词(定额/子目/含量/消耗量)的单元格: %d" % (tot_hit_code, tot_kw))
    for s in sample_kw:
        print("       样例:", s)

print("")
print("== 2) .jgs 材料价格库清点")
jgs = []
for dp, dns, fns in os.walk(SJMS):
    for f in fns:
        if f.lower().endswith(".jgs"):
            jgs.append(os.path.join(dp, f))
print("   .jgs 总数:", len(jgs))
for p in sorted(jgs)[:15]:
    print("     %9d B  %s" % (os.path.getsize(p), p.replace(SJMS, "…")))

print("")
print("== 3) 40# 七本对账表")
p = os.path.join(ROOT, "out", "gcs_export", "_对账表.csv")
rows = list(csv.DictReader(open(p, encoding="utf-8-sig")))
for r in rows:
    if r["文件"].startswith("40#"):
        print("   %-34s 行=%-3s Σ=%-14s 块=%-16s 差=%-10s %s"
              % (r["文件"], r["行数"], r["Σ合价"], r["对账费用块"], r["差"], r["状态"]))
