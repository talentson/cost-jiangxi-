# -*- coding: utf-8 -*-
"""从 GBQ7 对象流抽「广联达计算表达式」并核 34 表名的实际出现形式。"""
import os, re, csv, collections

OD = r"D:\dsh\计价软件\out\engine"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

rows = list(csv.DictReader(open(os.path.join(OD, "gbq7_对象流_全部UTF16串.csv"),
                               encoding="utf-8-sig", newline="")))
strs = list(dict.fromkeys(r["字符串"] for r in rows))
p("去重 UTF-16 串 =", len(strs))

# 1) 表名出现（.gxt 的 34 表）
idx = os.path.join(r"D:\dsh\计价软件\out\jx_interface", "映射_NodeRule.csv")
gxt = []
for r in csv.DictReader(open(idx, encoding="utf-8-sig", newline="")):
    t = r.get("GSP表") or ""
    if t and t not in gxt:
        gxt.append(t)
p("")
p("## .gxt 34 表名在 GBQ7 对象流中的出现形式")
hit, miss = [], []
alltext = "\n".join(strs)
for t in gxt:
    short = t.split(":")[-1]
    if t in alltext:
        hit.append((t, "全名"))
    elif short in alltext and len(short) > 3:
        hit.append((t, "短名"))
    else:
        miss.append(t)
p("- 命中 %d / %d" % (len(hit), len(gxt)))
p("- 命中清单: %s" % hit)
p("- 未命中: %s" % miss)

# 2) 表达式串
FORMULA = re.compile(r"(FBFX:|CSXM:|GBQ4[A-Za-z]|FRound|FloatToStr|ISNULL|PrecisionOption|RMBNum|\.count|\[)")
forms = [r for r in rows if FORMULA.search(r["字符串"])]
p("")
p("## 表达式串")
p("- 命中 %d 条（去重 %d）" % (len(forms), len(set(r["字符串"] for r in forms))))
op = os.path.join(OD, "gbq7_计算表达式串.csv")
with open(op, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["文件", "序号", "字节偏移", "表达式"])
    w.writeheader()
    for r in forms:
        w.writerow({"文件": r["文件"], "序号": r["序号"], "字节偏移": r["字节偏移"], "表达式": r["字符串"]})
p("- 写出 %s" % op)

# 3) 函数/字段名统计
fn = collections.Counter(re.findall(r"\b(GBQ4[A-Za-z]+|FRound|FloatToStr|RMBNum|Dummy)\b", alltext))
opt = collections.Counter(re.findall(r"PrecisionOption\.([A-Za-z]+)", alltext))
flags = collections.Counter(re.findall(r"\b(Is[A-Z][A-Za-z]+)\b", alltext))
p("")
p("- 广联达自有函数 top: %s" % fn.most_common(10))
p("- PrecisionOption 取值: %s" % dict(opt))
p("- Is* 标志位: %s" % flags.most_common(12))

# 4) 抽 8 条样例
p("")
p("## 样例表达式（前 8 条）")
seen = set()
n = 0
for r in forms:
    s = r["字符串"]
    if s in seen or len(s) < 20:
        continue
    seen.add(s); n += 1
    p("  [%s 0x%s] %s" % (r["文件"], r["字节偏移"][2:], s[:150]))
    if n >= 8:
        break

open(os.path.join(r"D:\dsh\计价软件\_recon", "gbq7_formulas.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten _recon/gbq7_formulas.txt")
