# -*- coding: utf-8 -*-
"""① 取费字典未命中的精确名单 ② 未命中 .gxt 表名的子串计数（判「以字段名出现」是否成立）"""
import os, re, csv, collections

OD = r"D:\dsh\计价软件\out"
ED = os.path.join(OD, "engine")
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

rows = list(csv.DictReader(open(os.path.join(ED, "gbq7_对象流_全部UTF16串.csv"),
                               encoding="utf-8-sig", newline="")))
strs = list(dict.fromkeys(r["字符串"] for r in rows))
alltext = "\n".join(strs)
p("去重串 =", len(strs))

fee = list(csv.DictReader(open(os.path.join(OD, "gbq7_取费字段字典.csv"), encoding="utf-8-sig", newline="")))
fee_names = [r["基名"] for r in fee]
miss = [n for n in fee_names if n not in alltext]
p("")
p("## ① 取费字典 %d 条，未命中 %d 条：" % (len(fee_names), len(miss)))
for n in miss:
    p("   - %s" % n)

# ② 未命中的 .gxt 表名
idx = os.path.join(OD, "jx_interface", "映射_NodeRule.csv")
gxt = []
for r in csv.DictReader(open(idx, encoding="utf-8-sig", newline="")):
    t = r.get("GSP表") or ""
    if t and t not in gxt:
        gxt.append(t)
p("")
p("## ② .gxt 表名 %d 个，逐个子串计数" % len(gxt))
zero, nonzero = [], []
for t in gxt:
    short = t.split(":")[-1]
    cnt_full = alltext.count(t)
    cnt_short = len(re.findall(r"(?<![A-Za-z0-9_:])" + re.escape(short) + r"(?![A-Za-z0-9_])", alltext))
    if cnt_full == 0 and cnt_short == 0:
        zero.append(t)
    else:
        nonzero.append((t, cnt_full, cnt_short))
p("- 全名/短名 token 均 0 次 = %d: %s" % (len(zero), zero))
p("- 有命中 = %d: %s" % (len(nonzero), nonzero))

# 复核「金额/费率以 父表.Amount 出现」的说法
p("")
p("## ③ 校验「父表.Amount / .Rate 字段」是否真实存在")
for pat in ["FBFX:BQItem.Amount", "FBFX:BQItem.Rate", "FBFX:BQItemTitle.Amount",
            "CSXM:MeasureItem.Amount", "FBFX:NormItem.Amount"]:
    p("   %-28s 子串次数 = %d" % (pat, alltext.count(pat)))
# 列出所有 XxxAmount / XxxRate 字段名
fld = sorted(set(re.findall(r"\b([A-Z][A-Za-z0-9]*?(?:Amount|Rate))\b", alltext)))
p("   流内出现的 *Amount/*Rate 字段名 %d 个（前 20）：%s" % (len(fld), fld[:20]))

open(os.path.join(r"D:\dsh\计价软件\_recon", "coverage_recheck.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten _recon/coverage_recheck.txt")
