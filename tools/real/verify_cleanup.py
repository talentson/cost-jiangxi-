# -*- coding: utf-8 -*-
"""收口核验：新 CSV 在位、报告 §8 引用已改、旧文件已归档、数据侧不再有活引用。"""
import os, re

OUT = r"D:\dsh\计价软件\out\real"
ARC = os.path.join(OUT, "_已更正_混口径_20261110")
new = os.path.join(OUT, "表04_下浮0945_逐本.csv")
print("新 CSV 在位:", os.path.exists(new), os.path.getsize(new) if os.path.exists(new) else "-")
print("旧 CSV 已移出顶层:", not os.path.exists(os.path.join(OUT, "表04_混口径_逐本.csv")))
print("旧 CSV 在归档:", os.path.exists(os.path.join(ARC, "表04_混口径_逐本.csv")),
      os.path.exists(os.path.join(ARC, "表04_总造价自相矛盾_逐本核查.csv")))
print("归档 README:", os.path.exists(os.path.join(ARC, "README_已更正.md")))

rep = os.path.join(OUT, "真实工程数据集_校验报告.md")
t = open(rep, encoding="utf-8").read()
sec = t[t.find("## 8. 表-04"):]
print("")
print("== 报告 §8 关键行")
for line in sec.splitlines()[:8]:
    print("  ", line[:120])
for kw in ("表04_下浮0945_逐本.csv", "_已更正_混口径_20261110", "下浮额", "不认定下浮合法"):
    print("  含 %-28s %s" % (kw, "✔" if kw in sec else "✘"))

print("")
print("== 数据侧脚本里仍写旧输出名的")
for fn in sorted(os.listdir(r"D:\dsh\计价软件\tools\real")):
    if not fn.endswith(".py"):
        continue
    s = open(os.path.join(r"D:\dsh\计价软件\tools\real", fn), encoding="utf-8", errors="ignore").read()
    if "表04_混口径_逐本" in s and fn != "archive_stale_artifacts.py":
        print("  ", fn)
