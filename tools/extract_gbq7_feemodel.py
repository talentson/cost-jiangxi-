# -*- coding: utf-8 -*-
"""从 GBQ7 对象流抽「取费模型字段字典」与「工程计价参数」，交付计算引擎。"""
import os, re, csv

OD = r"D:\dsh\计价软件\out"
UNIQ = os.path.join(OD, "gbq7_schema_串清单.txt")
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

uniq = [x.rstrip("\n") for x in open(UNIQ, encoding="utf-8") if x.strip()]
p("schema 去重串 =", len(uniq))

cjk = lambda s: bool(re.search(r"[\u4e00-\u9fff]", s))
ident = lambda s: bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", s))

# ---- 取费字段三元组：(基名) Rate / Amount / 基数字段，后跟中文名 ----
rows = []
ids = [i for i, s in enumerate(uniq) if ident(s)]
used = set()
for i in ids:
    s = uniq[i]
    if not s.endswith("Rate"):
        continue
    base = s[:-4]
    amt = base + "Amount"
    if amt not in uniq:
        continue
    # 中文名：在 Amount 之后最多 6 个元素内找第一个 CJK
    j = uniq.index(amt) if amt in uniq else i
    label = ""
    for k in range(j + 1, min(j + 7, len(uniq))):
        if cjk(uniq[k]):
            label = uniq[k]; break
    rows.append({"基名": base, "费率字段": s, "金额字段": amt,
                 "基数字段": base if base in uniq else "", "中文名": label})
    used.add(s)

# 中文名为启发式（取 Amount 之后首个中文字符串）；同一中文名重复出现时分不清归属，置空并标注
from collections import Counter
cnt = Counter(r["中文名"] for r in rows)
for r in rows:
    if r["中文名"] and cnt[r["中文名"]] > 1:
        r["中文名"] = ""

# ---- 工程计价参数 ----
params = [s for s in uniq if "region=" in s and "estiType=" in s]
p("")
p("## 取费字段字典 %d 条" % len(rows))
for r in rows:
    p("  %-24s %-22s %-8s %s" % (r["基名"], r["费率字段"], r["中文名"], r["金额字段"]))

p("")
p("## 工程计价参数 %d 条" % len(params))
for s in params[:6]:
    p("  " + s)

op = os.path.join(OD, "gbq7_取费字段字典.csv")
with open(op, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["基名", "费率字段", "金额字段", "基数字段", "中文名"])
    w.writeheader()
    for r in rows:
        w.writerow(r)
p("")
p("写出", op)

op2 = os.path.join(OD, "gbq7_工程计价参数.txt")
with open(op2, "w", encoding="utf-8") as f:
    f.write("\n".join(params))
p("写出", op2, "（%d 条）" % len(params))
