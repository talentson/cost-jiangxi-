# -*- coding: utf-8 -*-
"""从 42,168 个 Excel 里筛出「可能是表-09 导出件」的候选，供快速扫描。只读。"""
import csv, os, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
XL = r"D:\dsh\计价软件\_tmp\nas_xls.csv"
BK = r"D:\dsh\计价软件\_tmp\nas_books.csv"
OUT = r"D:\dsh\计价软件\_tmp\nas_xls_cand.csv"

xl = list(csv.DictReader(open(XL, encoding="utf-8-sig")))
bk = list(csv.DictReader(open(BK, encoding="utf-8-sig")))
print("Excel 总数", len(xl), Counter(r["ext"] for r in xl).most_common())
print("大小合计 %.1f GB" % (sum(int(r["size"]) for r in xl) / 1e9))

bookdirs = {os.path.dirname(r["path"]) for r in bk}
KW = ("清单", "计价", "预算", "结算", "投标", "报价", "分部分项", "分析", "综合单价", "工程")
cand, why = [], Counter()
for r in xl:
    name = os.path.basename(r["path"])
    d = os.path.dirname(r["path"])
    tags = []
    if d in bookdirs:
        tags.append("同目录有计价书")
    if any(k in name for k in KW):
        tags.append("名称含计价词")
    if tags:
        cand.append([r["path"], r["ext"], r["size"], "|".join(tags)])
        why[tags[0]] += 1
print("候选 %d 个（%.1f GB）" % (len(cand), sum(int(c[2]) for c in cand) / 1e9))
print("过滤原因", why.most_common())
with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh); w.writerow(["path", "ext", "size", "候选原因"]); w.writerows(cand)
print("->", OUT)
